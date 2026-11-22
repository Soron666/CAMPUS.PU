"""The local HTTP API, and the chat surface that sits on top of it.

FastAPI, bound to 127.0.0.1 by default.  The service is local-only on
purpose: the corpus and the model both live on the student's own machine,
and nothing here needs to be reachable from the network.

Three kinds of endpoint live here:

``/``
    The chat interface.  A single page, no build step, no CDN, because
    the assistant has to work with the network off.

``/chat``
    The conversation itself, as a server-sent event stream.  The
    retrieval runs first and the sources arrive *before* the answer, so
    the student can see what the assistant is reading while it writes.
    The answer then arrives token by token, and the citations are
    checked server-side and delivered with the end of the stream.

``/ask``, ``/search``, ``/health``, ``/corpus``
    The plain request/response surface, for scripts and for anything
    that does not want a conversation.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Iterator

from fastapi import FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

try:
    # ``UploadFile`` and ``File`` are what make a multipart upload
    # possible, and they need ``python-multipart`` to be installed.  The
    # import is guarded because a missing optional dependency must not
    # stop the whole assistant from starting: the rest of the system
    # works without it, and the upload door is simply not offered.
    from fastapi import File, Form, UploadFile

    MULTIPART_AVAILABLE = True
except ImportError:  # pragma: no cover - depends on the environment
    MULTIPART_AVAILABLE = False

from ..config import Settings
from ..conversation import ConversationStore
from ..corpus.store import IndexStore
from ..grounding.answerer import build_assistant
from ..llm.provider import build_provider
from ..retrieval.hybrid import HybridRetriever
from .. import APP_NAME, __version__
from .accounts import Accounts, build_router as build_account_router

WEB_DIR = Path(__file__).resolve().parent / "web"


def _asset_version() -> str:
    """A short token that changes whenever any web file changes.

    It is derived from the files on disk rather than from a number
    someone has to remember to bump, so it cannot go stale.
    """

    stamps = []
    for path in sorted(WEB_DIR.glob("*")):
        if path.is_file():
            stamps.append(f"{path.name}:{path.stat().st_mtime_ns}")
    digest = hashlib.sha256("|".join(stamps).encode("utf-8")).hexdigest()
    return digest[:10]


class AskRequest(BaseModel):
    question: str = Field(..., min_length=1, description="The question to answer.")
    top_k: int | None = Field(default=None, ge=1, le=20, description="How many passages to retrieve.")


class AskResponse(BaseModel):
    question: str
    answer: str
    refused: bool
    refusal_reason: str = ""
    confidence: float = 0.0
    citations: dict[str, Any] | None = None
    sources: list[dict[str, Any]] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    provider: str = ""
    model: str = ""
    elapsed_ms: float = 0.0
    #: True when the answer rests on the signed-in student's own record
    #: rather than on the university corpus.
    personal: bool = False
    #: Why the answer might be thinner than it should be -- "SIMS is not
    #: connected for this account".  These are not warnings about the
    #: answer.
    personal_notes: list[str] = Field(default_factory=list)


class SearchRequest(BaseModel):
    query: str = Field(..., min_length=1)
    top_k: int = Field(default=6, ge=1, le=20)


class ChatRequest(BaseModel):
    question: str = Field(default="", description="The question to answer.")
    session_id: str = Field(default="default", description="Which conversation this belongs to.")
    top_k: int | None = Field(default=None, ge=1, le=20)
    replace: bool = Field(
        default=False,
        description="Drop the last turn first, so 'ask again' does not double the question.",
    )


class CorrectionRequest(BaseModel):
    """An answer the student found to be wrong."""

    question: str = Field(..., min_length=1, description="The question that was answered wrongly.")
    answer: str = Field(..., min_length=1, description="The right answer.")
    source: str = Field(default="", description="Where the right answer comes from.")
    wrong_answer: str = Field(default="", description="What the assistant said instead.")


class KnowledgeRequest(BaseModel):
    """Material the student is teaching the assistant."""

    text: str = Field(..., min_length=1, description="The material itself.")
    title: str = Field(default="", description="What it is called.")
    source: str = Field(default="", description="Where it came from.")


def _sse(event: str, payload: dict[str, Any]) -> str:
    """One server-sent event."""

    return f"event: {event}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the FastAPI application."""

    settings = settings or Settings.from_env()
    settings.ensure_dirs()

    app = FastAPI(
        title=f"{APP_NAME} API",
        description=(
            "A local, offline assistant for students of the Department of CSE, "
            "Presidency University. Every answer is grounded in a curated corpus "
            "of official documents and carries a citation; when the corpus is "
            "silent, the assistant refuses."
        ),
        version=__version__,
    )

    state: dict[str, Any] = {
        "settings": settings,
        "retriever": None,
        "assistant": None,
        "sessions": ConversationStore(),
    }

    #: The account service.  One object, shared by the router and the
    #: chat endpoint, so there is exactly one way to find out who is
    #: asking and exactly one way to reach a personal record.
    accounts = Accounts(settings, state)
    state["accounts_service"] = accounts

    def _assistant():
        if state["assistant"] is None:
            store = IndexStore(settings)
            if not store.exists():
                raise HTTPException(
                    status_code=503,
                    detail="The corpus has not been indexed yet. Run 'campus-pu ingest' first.",
                )
            index = store.load()
            retriever = HybridRetriever(index, settings)
            state["retriever"] = retriever
            state["assistant"] = build_assistant(settings, retriever, build_provider(settings))
        return state["assistant"]

    def _personal_context(request: Request, question: str):
        """The signed-in student's own evidence for a question.

        Signed out, there is none: the corpus-only assistant is still
        perfectly usable, and a personal question without a signed-in
        student is answered from the corpus or refused.
        """

        user = accounts.current_user(request)
        if user is None:
            return None
        try:
            return accounts.resolver(user).collect(question)
        except Exception as error:  # noqa: BLE001 - reported to the student
            from ..personal import PersonalContext

            context = PersonalContext()
            context.notes.append(f"Your own record could not be read: {error}")
            return context

    # ------------------------------------------------------------------
    # the accounts
    # ------------------------------------------------------------------

    app.include_router(build_account_router(settings, state))

    # ------------------------------------------------------------------
    # the chat surface
    # ------------------------------------------------------------------

    if WEB_DIR.exists():
        app.mount("/static", StaticFiles(directory=str(WEB_DIR)), name="static")

    @app.middleware("http")
    async def _static_must_revalidate(request, call_next):
        """The interface must never be a stale copy of itself.

        The browser is allowed to cache the stylesheet, and it will: a
        page that keeps the old CSS after the CSS was changed is a
        page that looks broken for reasons nobody can find.  The files
        are a few kilobytes and they are on the same machine, so the
        browser revalidates them every time and the student always sees
        the interface that is actually installed.
        """

        response = await call_next(request)
        if request.url.path.startswith("/static/"):
            response.headers["Cache-Control"] = "no-cache, must-revalidate"
        return response

    @app.get("/")
    def index() -> HTMLResponse:
        """The chat interface.

        The asset URLs carry a version token derived from the files on
        disk.  Without it the browser is entitled to serve a cached
        stylesheet after the stylesheet has changed, and the result is
        an interface that is styled by rules that no longer exist -- a
        bug that looks like a CSS bug and is not one.
        """

        page = WEB_DIR / "index.html"
        if not page.exists():  # pragma: no cover - only if the bundle is broken
            raise HTTPException(status_code=404, detail="The chat interface is missing.")
        html = page.read_text(encoding="utf-8")
        version = _asset_version()
        html = html.replace("/static/styles.css", f"/static/styles.css?v={version}")
        html = html.replace("/static/app.js", f"/static/app.js?v={version}")
        # The logo is versioned for the same reason: a browser that has
        # cached the old mark would keep drawing it after the mark was
        # corrected, and the page would look broken for no visible cause.
        html = html.replace("/static/logo.svg", f"/static/logo.svg?v={version}")
        return HTMLResponse(html)

    @app.post("/chat")
    def chat(payload: ChatRequest, request: Request) -> StreamingResponse:
        """Answer a question as a stream of events.

        The order matters.  ``meta`` carries the sources the assistant
        read, and it arrives before a single token of the answer, so the
        student can see the evidence while the answer is being written.
        """

        assistant = _assistant()
        sessions: ConversationStore = state["sessions"]
        user = accounts.current_user(request)
        # A signed-in student's conversation belongs to their account.
        # The session id the browser sends is only used when nobody is
        # signed in.
        key = accounts.conversation_key(user, payload.session_id)
        conversation = sessions.get(key)

        if payload.replace and conversation.turns:
            # "Ask again" replaces the last turn rather than adding a
            # duplicate of it to the context.
            conversation.turns.pop()

        question = (payload.question or "").strip()

        def events() -> Iterator[str]:
            # The personal evidence is collected here, inside the
            # generator, so the response starts immediately and the
            # student sees the sources before the answer is written.
            personal = _personal_context(request, question)
            for event in assistant.ask_stream(
                question,
                top_k=payload.top_k,
                history=conversation,
                personal=personal,
            ):
                kind = str(event.get("type", "message"))
                body = {k: v for k, v in event.items() if k != "type"}

                if kind == "done":
                    answer = dict(body.get("answer") or {})
                    # The retrieval diagnostics are for the benchmark, not
                    # for the browser; the sources are already in the
                    # meta event.
                    answer.pop("retrieval", None)
                    answer.pop("retrieved_documents", None)
                    conversation.add(
                        question,
                        str(answer.get("answer", "")),
                        bool(answer.get("refused", False)),
                        list(answer.get("sources") or []),
                    )
                    yield _sse("done", {"answer": answer})
                    continue

                yield _sse(kind, body)

        return StreamingResponse(
            events(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "X-Accel-Buffering": "no",
            },
        )

    @app.get("/chat/history")
    def chat_history(request: Request, session_id: str = "default") -> dict[str, Any]:
        """The turns of one conversation, so the browser can restore it."""

        user = accounts.current_user(request)
        key = accounts.conversation_key(user, session_id)
        conversation = state["sessions"].get(key)
        return {"turns": [turn.to_dict() for turn in conversation.turns]}

    # ------------------------------------------------------------------
    # what the student has taught it
    # ------------------------------------------------------------------

    def _drop_cached_index() -> None:
        """Forget the loaded index so the next question reads the new one."""

        state["assistant"] = None
        state["retriever"] = None

    from ..knowledge import on_reindex as _on_reindex

    _on_reindex(_drop_cached_index)

    @app.get("/knowledge")
    def knowledge() -> dict[str, Any]:
        """Everything the student has supplied, with its provenance."""

        from ..knowledge import knowledge_summary, reindex_status

        summary = knowledge_summary(settings)
        summary["reindex"] = reindex_status()
        return summary

    @app.post("/corrections")
    def corrections(request: CorrectionRequest) -> dict[str, Any]:
        """Record that an answer was wrong, and learn from it.

        The correction is written as a document with its own provenance,
        and the index is rebuilt in the background so it can be read from
        the next question onwards.
        """

        from ..knowledge import correction_from_answer

        try:
            item = correction_from_answer(
                settings,
                question=request.question,
                wrong_answer=request.wrong_answer,
                correct_answer=request.answer,
                source=request.source,
                supplied_by=settings.user_name,
            )
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error

        return {
            "saved": True,
            "item": item.to_dict(),
            "message": (
                "Saved. The index is being rebuilt now -- a few seconds -- "
                "so the next question can reach it."
            ),
        }

    @app.post("/knowledge")
    def teach(request: KnowledgeRequest) -> dict[str, Any]:
        """Teach it a document the student typed or pasted.

        The other door -- ``/corrections`` -- fixes an answer that was
        wrong.  This one adds material the assistant has never seen: a
        notice, a lecture note, a table of course codes.  It is saved
        as the student's material, never as an official document, and
        the index is rebuilt in the background.
        """

        from ..knowledge import add_text_document

        try:
            item = add_text_document(
                settings,
                request.text,
                title=request.title,
                source=request.source,
                supplied_by=settings.user_name,
            )
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error

        return {
            "saved": True,
            "item": item.to_dict(),
            "message": (
                "Saved. The index is being rebuilt now, so the next question "
                "can reach it."
            ),
        }

    # ------------------------------------------------------------------
    # uploading a file
    # ------------------------------------------------------------------

    #: The largest upload accepted.  A student's notice, a course
    #: outline or a photograph of a result sheet is far smaller than
    #: this; a file this big is a mistake, and reading it would take
    #: longer than the student would wait.
    MAX_UPLOAD_BYTES = 32 * 1024 * 1024

    if MULTIPART_AVAILABLE:

        @app.post("/knowledge/upload")
        async def upload(
            file: UploadFile = File(...),
            title: str = Form(default=""),
            source: str = Form(default=""),
            notes: str = Form(default=""),
        ) -> dict[str, Any]:
            """Teach it a file: a PDF, a spreadsheet, a picture.

            The file is written to a temporary place, checked, copied into
            the corpus with its provenance, and then the index is rebuilt
            in the background so the next question can reach it.

            A picture is read by a model that can see, and that takes
            longer than a spreadsheet takes, so the answer says which
            happened.
            """

            from ..knowledge import add_upload

            name = file.filename or "upload"
            suffix = Path(name).suffix.lower()

            payload = await file.read()
            if not payload:
                raise HTTPException(status_code=400, detail=f"'{name}' is empty.")
            if len(payload) > MAX_UPLOAD_BYTES:
                raise HTTPException(
                    status_code=413,
                    detail=(
                        f"'{name}' is {len(payload) // (1024 * 1024)} MB, which is "
                        "more than this assistant takes. A notice, a course "
                        "outline or a photograph is far smaller."
                    ),
                )

            # A temporary file that is cleaned up whatever happens.  The
            # copy that matters is made inside the corpus by the
            # knowledge layer, which is the only place that writes there.
            import tempfile

            handle = tempfile.NamedTemporaryFile(
                suffix=suffix or "", delete=False
            )
            try:
                handle.write(payload)
                handle.close()
                # Reading a picture waits for a model that can see, and
                # that can take half a minute.  It is blocking work, so
                # it is put in a thread: an assistant that freezes
                # while one picture is being read cannot answer the
                # next question, and a student would see a dead server
                # rather than a slow one.
                item = await run_in_threadpool(
                    add_upload,
                    settings,
                    handle.name,
                    filename=name,
                    title=title,
                    source=source,
                    notes=notes,
                    supplied_by=settings.user_name,
                )
            except ValueError as error:
                raise HTTPException(status_code=400, detail=str(error)) from error
            except FileNotFoundError as error:
                raise HTTPException(status_code=400, detail=str(error)) from error
            finally:
                try:
                    Path(handle.name).unlink()
                except OSError:
                    pass

            was_picture = item.kind == "image"
            message = (
                "Saved, and the text was read out of it. The index is being "
                "rebuilt now, so the next question can reach it."
                if was_picture
                else "Saved. The index is being rebuilt now, so the next "
                "question can reach it."
            )
            if was_picture and "could not be read" in (item.notes or ""):
                message = (
                    "Saved, but the text in the picture could not be read. "
                    + item.notes
                )

            return {
                "saved": True,
                "item": item.to_dict(),
                "message": message,
            }

    else:  # pragma: no cover - depends on the environment

        @app.post("/knowledge/upload")
        async def upload_unavailable() -> dict[str, Any]:
            raise HTTPException(
                status_code=501,
                detail=(
                    "Uploading needs one more package: python-multipart. "
                    "Install it with 'pip install python-multipart' and "
                    "restart the assistant."
                ),
            )

    # ------------------------------------------------------------------
    # the plain request/response surface
    # ------------------------------------------------------------------

    @app.get("/api")
    def api_root() -> dict[str, Any]:
        return {
            "name": APP_NAME,
            "version": __version__,
            "mode": "local, offline",
            "endpoints": [
                "/", "/chat", "/ask", "/search", "/health", "/corpus",
                "/signup", "/login", "/logout", "/me",
                "/me/connectors", "/personal/summary", "/personal/links",
            ],
        }

    @app.get("/health")
    def health() -> dict[str, Any]:
        store = IndexStore(settings)
        indexed = store.exists()
        summary = store.load().summary() if indexed else {}

        # Which backend will actually answer.  It is reported because
        # the fallback is honest but it is not the same thing: when the
        # local model is not running, the assistant can only quote the
        # corpus, and the student should be told that rather than
        # discovering it from the quality of the answers.
        provider = "unknown"
        model = ""
        try:
            built = build_provider(settings)
            provider = built.name
            model = getattr(built, "model", "") or ""
        except Exception:  # noqa: BLE001 - the point is to report anything
            pass

        return {
            "status": "ok" if indexed else "no-index",
            "indexed": indexed,
            "corpus": summary,
            "provider": provider,
            "model": model,
        }

    @app.get("/corpus")
    def corpus() -> dict[str, Any]:
        store = IndexStore(settings)
        if not store.exists():
            raise HTTPException(status_code=503, detail="The corpus has not been indexed yet.")
        index = store.load()
        return {
            "summary": index.summary(),
            "documents": [
                {
                    "doc_id": document.doc_id,
                    "title": document.title,
                    "authority": document.authority,
                    "pages": document.page_count,
                    "url": document.url,
                    "alt_urls": list(document.alt_urls),
                    "publisher": document.publisher,
                }
                for document in index.documents
            ],
        }

    @app.post("/search")
    def search(request: SearchRequest) -> dict[str, Any]:
        assistant = _assistant()
        retriever = state["retriever"]
        result = retriever.search(request.query, top_k=request.top_k)
        return result.to_dict()

    @app.post("/ask", response_model=AskResponse)
    def ask(payload: AskRequest, request: Request) -> AskResponse:
        assistant = _assistant()
        personal = _personal_context(request, payload.question)
        answer = assistant.ask(payload.question, top_k=payload.top_k, personal=personal)
        body = answer.to_dict()
        citations = body.pop("citations", None)
        body.pop("retrieval", None)
        return AskResponse(
            question=body["question"],
            answer=body["answer"],
            refused=body["refused"],
            refusal_reason=body["refusal_reason"],
            confidence=body["confidence"],
            citations=citations,
            sources=body["sources"],
            warnings=body["warnings"],
            provider=body["provider"],
            model=body["model"],
            elapsed_ms=body["elapsed_ms"],
            personal=body["personal"],
            personal_notes=body["personal_notes"],
        )

    return app


app = None  # populated lazily by `campus-pu serve`


def get_app() -> FastAPI:
    """Entry point for 'uvicorn campus_pu.api.app:get_app --factory'."""

    return create_app(Settings.from_env())
