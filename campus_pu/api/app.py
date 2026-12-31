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

import datetime
import hashlib
import json
import re
import threading
import time
import urllib.parse
from pathlib import Path
from collections.abc import Mapping
from typing import Any, Iterator

from fastapi import FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import HTMLResponse, JSONResponse, Response, StreamingResponse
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
from ..conversation import Conversation, ConversationStore, is_correction
from .. import scope
from ..corpus.store import IndexStore
from .. import bilingual
from ..grounding.answerer import build_assistant
from ..llm.provider import build_provider
from ..retrieval.hybrid import HybridRetriever
from ..refresh import BackgroundRefresher, PhoneWatcher
from .. import APP_NAME, __version__
from .accounts import Accounts, build_router as build_account_router

WEB_DIR = Path(__file__).resolve().parent / "web"

#: How often PUPA is allowed to do something surprising.  A day is the
#: unit in which "now and then" means something: once a minute is a
#: noise, and a student who has to read past the surprises stops
#: reading the panel at all.
_SURPRISE_PERIOD = 86400.0

#: How many of the important things are announced at once.  Three is
#: enough to be worth interrupting for, and enough is better than a
#: wall.
_IMPORTANT_PER_POLL = 3

#: What each cached record is, in the words the student reads.  The key
#: is the record's own name in the account store, the title says what it
#: holds and the detail says where it came from.
_CACHED_SOURCES: dict[str, tuple[str, str]] = {
    "sims": ("Your SIMS record", "attendance, results, courses and fees"),
    "classroom": ("Your Google Classroom", "your courses and coursework"),
    "calendar": ("Your Google Calendar", "your events"),
    "notices": ("Notices", "announcements from your classrooms and groups"),
    "website": ("The pages you asked me to watch", "collected pages"),
    "facebook": ("The Facebook page you chose", "collected posts"),
    "whatsapp": ("Your WhatsApp groups", "the messages in them"),
    "meet": ("The last Google Meet you made", "one meeting"),
    "zoom_meeting": ("The last Zoom meeting you made", "one meeting"),
    "google_signin": ("The Google sign-in", "the sign-in that was in progress"),
    "pupa_surprise": ("Her surprise", "the one she is saving for you"),
    "pupa_activity": ("What she has been reading", "what she has already told you"),
    "chip_rotation": ("Her chip rotation", "which questions she offers"),
}

#: The titles of the connections, in the student's words.
_CONNECTOR_TITLES: dict[str, str] = {
    "sims": "SIMS",
    "google": "Google Classroom & Calendar",
    "zoom": "Zoom",
    "whatsapp": "WhatsApp",
    "website": "University website",
    "facebook": "Facebook page",
}


def _record_count(payload: dict[str, Any]) -> int:
    """How many things a cached record holds.

    A record is a bag of lists, so the count is the size of the first
    list in it.  When there is no list, the record holds one thing.
    """

    if not isinstance(payload, dict):
        return 0
    for value in payload.values():
        if isinstance(value, list):
            return len(value)
    return 1 if payload else 0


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
    #: What went wrong, if something did.
    #:
    #: This is here because of what it hides.  The plain JSON API dropped
    #: the error, and a question the model backend could not answer came
    #: back as an ordinary refusal -- so a coverage run against an
    #: exhausted API quota was scored as 31 refusals and a pass rate of
    #: 57/72, when it was not a measurement of the assistant at all.
    #: A caller has to be able to tell an answer the assistant refused
    #: to give from an answer the backend never gave.
    error: str = ""
    #: True when the answer could not be produced at all -- the backend
    #: failed, or the model was not reachable.
    failed: bool = False
    #: True when the answer rests on the signed-in student's own record
    #: rather than on the university corpus.
    personal: bool = False
    #: Why the answer might be thinner than it should be -- "SIMS is not
    #: connected for this account".  These are not warnings about the
    #: answer.
    personal_notes: list[str] = Field(default_factory=list)
    #: The same answer with the markdown, the citations and the tables
    #: taken out -- what a voice should say.  The streaming endpoint has
    #: always sent it; this one sends it too, so that a client of the
    #: plain JSON API can speak the answer as well.
    speech: str = ""


class SearchRequest(BaseModel):
    query: str = Field(..., min_length=1)
    top_k: int = Field(default=6, ge=1, le=20)


class VoiceRequest(BaseModel):
    #: The text to speak.  It is the answer with the markdown, the
    #: citations and the tables taken out, because a table read aloud
    #: is noise.
    text: str = Field(..., min_length=1)
    #: The name of the installed voice to use, when the student has
    #: picked one.  Empty means the system's default.
    voice: str = Field(default="")


class LLMKeyRequest(BaseModel):
    api_key: str = Field(default="", description="A Gemini API key. Never returned.")


class ChatRequest(BaseModel):
    question: str = Field(default="", description="The question to answer.")
    session_id: str = Field(default="default", description="Which conversation this belongs to.")
    top_k: int | None = Field(default=None, ge=1, le=20)
    replace: bool = Field(
        default=False,
        description="Drop the last turn first, so 'ask again' does not double the question.",
    )


class CommandRequest(BaseModel):
    """One of the things the student can tell the assistant to do."""

    command: str = Field(default="", description="The name of the command, e.g. 'missing'.")
    text: str = Field(
        default="",
        description="What the student typed, when the command is worked out from it.",
    )
    question: str = Field(
        default="",
        description="The line the student typed, kept so the conversation remembers it.",
    )
    session_id: str = Field(default="default", description="Which conversation this belongs to.")


class MemoryRequest(BaseModel):
    """One piece of the student's own shorthand, taught to the assistant."""

    phrase: str = Field(default="", description="The words the student uses.")
    expansion: str = Field(default="", description="What those words means.")


class SuggestRequest(BaseModel):
    """A line the student typed, which may have been meant as a command."""

    text: str = Field(default="", description="What the student wrote.")
    live: bool = Field(
        default=False,
        description="True when the strip above the composer is asking, and "
        "not the recommendation under an answer.  The strip has to appear "
        "while the student is still reading, so it is given less time.",
    )


class ProfileRequest(BaseModel):
    """One thing the student has told PUPA about herself."""

    fact: str = Field(
        default="",
        description="The whole sentence, e.g. 'my name is Rasel'.",
    )


class ReminderRequest(BaseModel):
    """A reminder the student is asking for."""

    text: str = Field(
        default="",
        description="What to be reminded of, e.g. 'submit the ENG 105 assignment'.",
    )
    when: str = Field(
        default="",
        description="When, in the student's own words, e.g. 'tomorrow at 11'.",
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


def _live_status(
    snapshot: dict[str, Any],
    interval: float | Mapping[str, Any],
    now: float | None = None,
    *,
    fallback_interval: float | None = None,
) -> dict[str, Any]:
    """Report per-source freshness separately from worker liveness.

    ``live`` means at least one source is within its own freshness window;
    it does not mean every source is current or delivered in real time.
    """

    current = time.time() if now is None else float(now)

    def positive_seconds(value: Any) -> float | None:
        if isinstance(value, bool):
            return None
        try:
            seconds = float(value)
        except (TypeError, ValueError):
            return None
        return seconds if 0 < seconds < float("inf") else None

    snapshot_intervals = snapshot.get("interval")
    if isinstance(snapshot_intervals, Mapping):
        source_intervals = snapshot_intervals
    elif isinstance(interval, Mapping):
        source_intervals = interval
    else:
        source_intervals = {}
    numeric_interval = (
        None if isinstance(interval, Mapping) else positive_seconds(interval)
    )
    if isinstance(snapshot_intervals, Mapping):
        global_interval = positive_seconds(fallback_interval) or numeric_interval or 10.0
    else:
        global_interval = (
            positive_seconds(snapshot_intervals)
            or numeric_interval
            or positive_seconds(fallback_interval)
            or 10.0
        )

    report = snapshot.get("last_report") or {}
    pass_at = float(report["at"]) if report.get("at") else None
    pass_age = max(0.0, current - pass_at) if pass_at is not None else None
    sources = snapshot.get("sources") or {}
    reads = [
        float(info["read_at"])
        for info in sources.values()
        if isinstance(info, dict) and info.get("read_at")
    ]
    read_at = max(reads) if reads else None
    read_age = max(0.0, current - read_at) if read_at is not None else None
    worker_live = pass_age is not None and pass_age <= global_interval * 3
    source_status = {}
    for name, info in sources.items():
        stamp = float(info["read_at"]) if info.get("read_at") else None
        age = max(0.0, current - stamp) if stamp is not None else None
        source_interval = positive_seconds(source_intervals.get(name)) or global_interval
        source_status[name] = {
            "seconds_ago": round(age, 1) if age is not None else None,
            "interval_seconds": source_interval,
            "live": age is not None and age <= source_interval * 3,
            "idle": bool(info.get("idle", False)),
        }
    fresh = any(info["live"] for info in source_status.values())
    result = {
        "live": fresh,
        "interval": global_interval,
        "last_pass_at": pass_at,
        "last_pass_seconds_ago": round(pass_age, 1) if pass_age is not None else None,
        "worker_live": worker_live,
        "worker_seconds_ago": round(pass_age, 1) if pass_age is not None else None,
        "last_read_at": read_at,
        "last_read_seconds_ago": round(read_age, 1) if read_age is not None else None,
        "passes": report.get("passes", 0),
        "accounts": report.get("accounts", 0),
        "sources": source_status,
    }
    modes = snapshot.get("modes")
    if isinstance(modes, Mapping):
        result["modes"] = dict(modes)
    return result


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the FastAPI application."""

    settings = settings or Settings.from_env()
    settings.ensure_dirs()

    # The accounts of an older copy of CAMPUS.PU are brought into the
    # shared place first: the Gemini key the student pasted comes with
    # them, and the model is chosen from that key.
    try:
        from ..accounts import migrate_to_shared_place

        migrate_to_shared_place(settings)
    except Exception:  # noqa: BLE001 - a migration must not stop the service
        pass

    # A Gemini key pasted into the page on an earlier run.
    from .. import llm_settings

    llm_settings.apply(settings)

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
        # Bumped whenever the cached index is dropped, so an assistant that
        # was being built from the old index (by the warm-up thread, or by a
        # request) is thrown away instead of being stored.
        "generation": 0,
        # The two things Meta and Google need to be told about this
        # service: the token its webhook handshake is checked against,
        # and the address the internet can reach it at.
        "whatsapp_verify_token": settings.whatsapp_verify_token,
        "base_url": settings.public_url,
    }

    def _warm_up() -> None:
        """Load the index, the embedder and the model before the first question.

        The first question after launch is the slow one: it pays for
        reading the index, loading the embedding model and loading the
        language model.  Doing it here, in the background, moves that
        cost to before anyone is waiting.  It is an optimisation only --
        any failure is swallowed and the first question simply pays as
        it did before.
        """

        try:
            assistant = _assistant()
            retriever = state.get("retriever")
            if retriever is not None:
                retriever.search("admission requirements")
            warm = getattr(getattr(assistant, "provider", None), "warm", None)
            if callable(warm):
                warm()
        except Exception:  # noqa: BLE001
            pass

    @app.on_event("startup")
    def _start_warm_up() -> None:
        if settings.warmup:
            threading.Thread(target=_warm_up, name="campus-pu-warmup", daemon=True).start()

    #: The account service.  One object, shared by the router and the
    #: chat endpoint, so there is exactly one way to find out who is
    #: asking and exactly one way to reach a personal record.
    accounts = Accounts(settings, state)
    state["accounts_service"] = accounts

    # The refresher keeps each signed-in student’s own record current
    # while the service is up.  It runs in the background so that a
    # question is answered from a record that was read a moment ago,
    # instead of the answer waiting for SIMS, Google and Zoom to answer
    # three questions of their own first.
    #
    # It is built when the service starts rather than when it is
    # created, so that a service which is never asked about an account
    # never opens the account database.
    refresher_thread: BackgroundRefresher | None = None

    @app.on_event("startup")
    def _start_refresher() -> None:
        nonlocal refresher_thread
        if not settings.connector_refresh_enabled:
            return
        refresher_thread = BackgroundRefresher(
            accounts.refresher, interval=float(settings.connector_refresh_seconds)
        )
        state["refresher_thread"] = refresher_thread
        refresher_thread.start()

    # The phone has its own thread and its own clock.  The other
    # sources are read every five minutes, because a student's record
    # does not change minute by minute -- but a message in a group chat
    # is a question being asked now, and the whole point of linking a
    # phone is that PUPA hears about it while the conversation is going
    # on.  The thread also watches the bridge and starts it again when
    # it is found dead: the session is on disk, so it comes back by
    # itself and the student has nothing to do.
    phone_thread: PhoneWatcher | None = None

    @app.on_event("startup")
    def _start_phone() -> None:
        nonlocal phone_thread
        if not settings.connector_refresh_enabled:
            return
        # A phone that was linked before the service knew whose it was
        # has no owner, and an unowned phone is a phone that nobody
        # reads.  The account that signed in last takes it, so a student
        # who has already linked their phone does not have to link it
        # again.
        try:
            accounts.adopt_the_phone()
        except Exception:  # noqa: BLE001 - the phone is optional
            pass
        phone_thread = PhoneWatcher(
            accounts.refresher, interval=float(settings.phone_poll_seconds)
        )
        state["phone_thread"] = phone_thread
        phone_thread.start()

        # If a phone was already linked, resume the bridge so the
        # student doesn't have to scan a code again.  The session is on
        # disk and the bridge reconnects by itself.
        try:
            if accounts.whatsapp_link.session_exists():
                accounts.whatsapp_link.resume()
        except Exception:  # noqa: BLE001 - the phone is optional
            pass

    @app.on_event("shutdown")
    def _stop_phone() -> None:
        if phone_thread is not None:
            phone_thread.stop()
        # The bridge is a child process, and a child process that
        # outlives the service holds the port and the session open.
        try:
            accounts.whatsapp_link.stop()
        except Exception:  # noqa: BLE001 - the service is stopping anyway
            pass

    @app.on_event("shutdown")
    def _stop_refresher() -> None:
        if refresher_thread is not None:
            refresher_thread.stop()
        # The account database is closed with the service, so the file is
        # not left locked on the machine after the service has stopped.
        accounts.close()

    def _assistant():
        while True:
            current = state["assistant"]
            if current is not None:
                return current
            generation = state["generation"]
            store = IndexStore(settings)
            if not store.exists():
                raise HTTPException(
                    status_code=503,
                    detail="The corpus has not been indexed yet. Run 'campus-pu ingest' first.",
                )
            index = store.load()
            retriever = HybridRetriever(index, settings)
            assistant = build_assistant(settings, retriever, build_provider(settings))
            if state["generation"] == generation:
                state["retriever"] = retriever
                state["assistant"] = assistant
                return assistant
            # The index changed while this one was being built: start again.

    def _talking_memory(user):
        """The student’s own way of speaking, if they have taught any.

        The memory belongs to the account, so it is kept beside the
        account's other records rather than in the browser: the words a
        student taught PUPA are still known after the page is closed
        and after the service restarts.
        """

        if user is None:
            return None
        from ..memory import TalkingMemory, memory_path

        try:
            path = memory_path(settings.data_dir, str(user.id))
            return TalkingMemory(path)
        except Exception:  # noqa: BLE001 - a memory that cannot be read is not a failure
            return None

    def _empty_records():
        """An empty set of records, for a command that needs no account."""

        from ..commands import Records

        return Records()

    def _profile(user):
        """What the student has told PUPA about herself.

        The profile belongs to the account, so it is kept beside the
        account's other records rather than in the browser: what a
        student told PUPA about herself is still known after the page is
        closed and after the service restarts.
        """

        if user is None:
            return None
        from ..profile import Profile, profile_path

        try:
            return Profile(profile_path(settings.data_dir, str(user.id)))
        except Exception:  # noqa: BLE001 - a profile that cannot be read is empty
            return None

    def _reminder_store(user):
        """The student's reminders, if they have any."""

        if user is None:
            return None
        from ..reminders import ReminderStore, reminders_path

        try:
            return ReminderStore(reminders_path(settings.data_dir, str(user.id)))
        except Exception:  # noqa: BLE001 - no reminders if the file cannot be read
            return None

    # The ways a student teaches the assistant a word of their own.
    #
    # "remember that hw means homework" is a sentence, not a question,
    # and it is the only way a student can say it.  The patterns are
    # narrow on purpose: a line that merely mentions the word "means"
    # is a question about the university, and must not be swallowed.
    _TEACH_PATTERNS = (
        re.compile(
            r"^\s*(?:please\s+)?(?:remember|note|keep)\s+that\s+(.{1,60}?)\s+"
            r"(?:means|refers to|stands for|is called)\s+(.{1,80}?)\s*[.!?]?\s*$",
            re.IGNORECASE,
        ),
        re.compile(
            r"^\s*(?:from now on|when i say)\s+(?:i mean\s+)?(.{1,60}?)\s*,?\s*"
            r"(?:i mean|means|refers to)\s+(.{1,80}?)\s*[.!?]?\s*$",
            re.IGNORECASE,
        ),
        re.compile(
            r"^\s*(?:forget|unlearn)\s+(?:that\s+)?(.{1,60}?)\s*[.!?]?\s*$",
            re.IGNORECASE,
        ),
    )

    def _taught_phrase(text: str) -> tuple[str, str] | None:
        """What the student is teaching, if this line is a lesson.

        Returns the phrase and what it means, or ``None`` when the line
        is not a lesson.  A lesson with nothing to learn from is
        refused rather than half-learned.
        """

        for pattern in _TEACH_PATTERNS[:2]:
            match = pattern.match(text or "")
            if not match:
                continue
            phrase = match.group(1).strip(" \"'")
            meaning = match.group(2).strip(" \"'")
            if phrase and meaning:
                return phrase, meaning
        return None

    def _forgotten_phrase(text: str) -> str:
        """The phrase the student wants to forget, if this line asks it."""

        match = _TEACH_PATTERNS[2].match(text or "")
        if not match:
            return ""
        return match.group(1).strip(" \"'")

    def _answer_events(
        answer: str, learned: dict[str, Any] | None = None
    ) -> Iterator[str]:
        """One answer, as the two events the page expects.

        The answer is short and plain, because a student who has just
        taught the assistant something wants to know that it took, not
        a paragraph about it.

        ``learned`` says **what was learned**, and the page uses it to
        show that the learning happened.  PUPA has a way of saying so,
        and a student who has just taught her a word should be able to
        watch her take it in.
        """

        yield _sse("meta", {"sources": []})
        payload: dict[str, Any] = {
            "answer": {
                "answer": answer,
                "sources": [],
                "citations": {},
                "refused": False,
                "personal": True,
            }
        }
        if learned:
            payload["learned"] = learned
        yield _sse("done", payload)

    def _answer_a_lesson(user, memory, taught, forgotten) -> Iterator[str]:
        """The answer to a lesson: what was learned, or what was not.

        The answer is short and plain, because a student who has just
        taught the assistant something wants to know that it took, not
        a paragraph about it.
        """

        if user is None or memory is None:
            answer = (
                "Sign in and I will remember that for your account. Right now "
                "there is no account to keep it with."
            )
            learned = None
        elif taught:
            phrase, meaning = taught
            learned = {"kind": "word", "phrase": phrase, "meaning": meaning}
            try:
                memory.remember(phrase, meaning)
            except ValueError:
                answer = "Tell me the words and what they mean, and I will keep them."
                learned = None
            else:
                answer = (
                    f"I will remember that **{phrase}** means **{meaning}**. "
                    "I will read it that way from now on."
                )
        else:
            removed = memory.forget(forgotten)
            learned = None
            answer = (
                f"I have forgotten **{forgotten}**."
                if removed
                else f"I had not learned **{forgotten}**, so there was nothing to forget."
            )
        yield from _answer_events(answer, learned)

    # The ways a student asks PUPA for a surprise.
    _SURPRISE_RE = re.compile(
        r"^\s*(?:please\s+)?(?:pupa[,:]?\s*)?(?:surprise me|do something surprising|"
        r"anything surprising|give me a surprise|surprise)\b",
        re.IGNORECASE,
    )

    def _answer_a_fact(user, taught_fact, forgotten_fact) -> Iterator[str]:
        """The answer to a fact about the student herself.

        A fact is kept with the account, and the answer says what was
        kept, so that the student can tell the difference between "I
        have it" and "I have said I have it".
        """

        from ..profile import name_of_forgetting

        profile = _profile(user)
        learned = None
        if user is None or profile is None:
            answer = (
                "Sign in and I will keep that with your account. Right now "
                "there is no account to keep it with."
            )
        elif taught_fact:
            kept = profile.remember_sentence(taught_fact)
            if kept is None:
                answer = (
                    "Tell me what it is about -- \"my name is Rasel\" -- and I "
                    "will keep it with your account."
                )
            else:
                learned = {
                    "kind": "fact",
                    "phrase": kept.key,
                    "meaning": kept.value,
                }
                answer = (
                    f"I will remember that your **{kept.key}** is "
                    f"**{kept.value}**. I will not have to be told again."
                )
        else:
            name = name_of_forgetting(forgotten_fact)
            if not name:
                answer = (
                    "Tell me which one to forget -- \"forget my semester\" -- "
                    "and I will take it back."
                )
            elif profile.forget(name):
                answer = f"I have forgotten your **{name}**."
            else:
                answer = (
                    f"I had not been told your **{name}**, so there was nothing "
                    "to forget."
                )
        yield from _answer_events(answer, learned)

    def _deadline_in_the_record(user, phrase):
        """The deadline the student’s own record has for this phrase.

        The record is read here rather than in a command, because a
        command answers a question and this is a thing to *do* with the
        answer.
        """

        from ..commands import find_deadline

        try:
            records = accounts.resolver(user).command_records()
        except Exception:  # noqa: BLE001 - a record that cannot be read is no record
            return None
        return find_deadline(records, phrase)

    def _reminder_moment(due: datetime.date) -> datetime.datetime | None:
        """When to remind the student about something that is due.

        The rule lives in the reminders module, where the rest of the
        reminder rules live, and it is this: the morning of the day
        **before** the deadline, so that there is a day to do it; and if
        that has already gone by, the morning of the deadline itself.
        """

        from .. import reminders as reminders_api

        return reminders_api.moment_before(due)

    def _answer_a_reminder(user, asked) -> Iterator[str]:
        """The answer to a request for a reminder.

        A reminder without a time is not set: the student is asked for
        the time instead, because a reminder that fires at the wrong
        moment is worse than no reminder at all.

        **Unless the student already has the thing.**  "Remind me about
        the lab report" names something that is in their own record,
        and the record knows when it is due.  So the time is not
        guessed at: it is read out of the assignment's own due date --
        the morning of the day before, so that there is a day to do it
        -- and the student is told exactly when.
        """

        from .. import reminders as reminders_api

        what, when_text = asked
        store = _reminder_store(user)
        if user is None or store is None:
            answer = (
                "Sign in and I will keep the reminder with your account. Right "
                "now there is no account to keep it with."
            )
        else:
            moment = reminders_api.parse_when(when_text) if when_text else None
            because = ""
            if moment is None:
                found = _deadline_in_the_record(user, what)
                if found is not None:
                    title, due = found
                    moment = _reminder_moment(due)
                    if moment is not None:
                        what = title
                        because = " -- that is the day before it is due"
            if moment is None:
                answer = (
                    "Tell me when -- \"tomorrow at 11\", \"in two hours\", "
                    "\"tonight\" -- and I will set it."
                )
            else:
                try:
                    reminder = store.add(what, moment)
                except ValueError:
                    answer = "Tell me what to remind you about, and I will set it."
                else:
                    answer = (
                        f"I will remind you to **{what}** on "
                        f"**{reminder.said()}**{because}."
                    )
        yield from _answer_events(answer)

    def _make_surprise(user, avoid: str = ""):
        """The surprise PUPA does next.

        Every part of it is a true thing about the student, or a drawing
        of a cat, which cannot be false.  Nothing here is invented.
        """

        from .. import surprise as surprise_api

        state: dict[str, Any] = {
            "courses": [],
            "important": [],
            "phrases": [],
            "facts": [],
            "questions": 0,
        }
        if user is not None:
            try:
                records = accounts.resolver(user).command_records()
                state["courses"] = records.courses
                state["important"] = records.important
            except Exception:  # noqa: BLE001 - a record that cannot be read says nothing
                pass
            memory = _talking_memory(user)
            if memory is not None:
                state["phrases"] = memory.summary()
            profile = _profile(user)
            if profile is not None:
                state["facts"] = profile.summary()
            try:
                chats = accounts.store.list_conversations(user)
                state["questions"] = sum(
                    int(chat.get("turns") or 0) for chat in chats
                )
            except Exception:  # noqa: BLE001 - no count if the chats cannot be read
                state["questions"] = 0
        return surprise_api.choose(state, avoid)

    def _answer_a_surprise(user) -> Iterator[str]:
        """A surprise, asked for."""

        found = _make_surprise(user)
        answer = f"**{found.title}**\n\n{found.text}"
        if found.art:
            answer += "\n\n" + found.art
        yield from _answer_events(answer)

    def _personal_context(request: Request, question: str, history=None):
        """The signed-in student's own evidence for a question.

        Signed out, there is none: the corpus-only assistant is still
        perfectly usable, and a personal question without a signed-in
        student is answered from the corpus or refused.
        """

        # Do not refresh even this student's connectors for a question
        # that asks for somebody else's private record.
        if scope.asks_for_another_students_private_record(question):
            return None

        user = accounts.current_user(request)
        if user is None:
            # A personal question asked while signed out still deserves an
            # honest answer.  No university document holds one student's
            # results, so the corpus would refuse it -- and the corpus
            # refusal tells the student to contact the Controller's
            # Office, when all they have to do is sign in.
            from ..personal import (
                RECORD_TOPICS,
                PersonalContext,
                _is_personal,
                detect_topics,
            )

            if _is_personal(question):
                context = PersonalContext()
                context.personal_question = True
                context.signed_out = True
                context.topics = detect_topics(question)
                context.personal_record_question = bool(
                    set(context.topics) & RECORD_TOPICS
                )
                context.notes.append(
                    "You are signed out, so your own record could not be read. "
                    "Sign in and ask again."
                )
                return context
            return None
        try:
            # Pull the data this question needs **before** the answer is
            # built, so that the answer is made from what is true now and
            # not from what was true a quarter of an hour ago.  The pull
            # is bounded and it only touches the sources the question
            # names, so a slow source cannot turn a question into a hang
            # and a question about the student's results does not wait
            # for Google Classroom.
            stale: list[str] = []
            if settings.on_demand_refresh and settings.connector_refresh_enabled:
                try:
                    report = accounts.refresher.refresh_for_question(
                        user,
                        question,
                        timeout=float(settings.on_demand_refresh_timeout),
                    )
                    stale = list(report.get("stale") or [])
                except Exception:  # noqa: BLE001 - the cached record still answers
                    pass
            resolver = accounts.resolver(user)
            if stale:
                context = resolver.collect(
                    question, history, skip_live_refresh=set(stale)
                )
                # A timed-out read can finish after its report was made.
                # Check the saved timestamp after collection so an update
                # that did complete is not described as stale.
                is_stale = getattr(
                    accounts.refresher, "_cached_record_is_stale", None
                )
                if callable(is_stale):
                    budget = max(
                        1.0, float(settings.on_demand_refresh_timeout)
                    )
                    stale = [
                        name for name in stale if is_stale(user, name, budget)
                    ]
            else:
                context = resolver.collect(question, history)
            if stale:
                # The student is told, because an answer from a record
                # that could not be re-read is an answer that might be
                # out of date, and the student is the one who knows.
                context.notes.append(
                    "I could not re-read "
                    + ", ".join(stale)
                    + " just now, so this answer is from the copy I last "
                    "read and it may be out of date."
                )
            return context
        except Exception as error:  # noqa: BLE001 - reported to the student
            from ..personal import PersonalContext

            context = PersonalContext()
            context.notes.append(f"Your own record could not be read: {error}")
            return context

    # ------------------------------------------------------------------
    # the accounts
    # ------------------------------------------------------------------

    app.include_router(build_account_router(settings, state, accounts))

    # ------------------------------------------------------------------
    # the chat surface
    # ------------------------------------------------------------------

    def _conversation_for(user: Any, session_id: str) -> Conversation:
        """Return the in-memory thread, restoring a signed-in one if absent."""

        key = accounts.conversation_key(user, session_id)
        conversation = state["sessions"].get(key)
        if user is None or conversation.turns:
            return conversation
        stored = accounts.store.get_conversation(user, session_id)
        if stored:
            return state["sessions"].put(key, Conversation.from_dict(stored))
        return conversation

    def _remember_conversation(
        user: Any, session_id: str, conversation: Conversation
    ) -> None:
        """Write a finished conversation to the account it belongs to.

        Signed out there is nobody to write it for, and the browser keeps
        its own list; the thread stays in memory for the length of the
        service's life.  Signed in, the thread is the student's, and it
        is written so that it survives a restart.
        """

        if user is None:
            return
        title = ""
        for turn in conversation.turns:
            if turn.question.strip():
                title = turn.question.strip()
                break
        if len(title) > 80:
            title = title[:79].rstrip() + "…"
        try:
            accounts.store.save_conversation(
                user,
                session_id,
                title=title,
                turns=[turn.to_dict() for turn in conversation.turns],
            )
        except Exception:  # noqa: BLE001 - a chat that cannot be saved is still answered
            return

    def _remember_the_web(user: Any, question: str, answer: dict[str, Any]) -> None:
        """Keep the pages the open web gave for this question.

        The answer is written from somebody else's page, and the page is
        worth keeping: the next time the same question comes, the page is
        read again instead of being searched for a second time, and the
        student is given the same address.

        Only the **external** sources are kept.  A passage from the
        university's own documents is already in the corpus, and keeping a
        copy of it would be a second corpus with all the trouble of one.
        """

        if user is None:
            return
        sources = answer.get("sources") or []
        external = [
            source
            for source in sources
            if isinstance(source, dict) and source.get("authority") == "external"
        ]
        if not external:
            return
        from .. import web_memory

        try:
            stored = accounts.store.get_record(user, "web_notes") or {}
            notes = [note for note in (stored.get("notes") or []) if isinstance(note, dict)]
            for source in external:
                url = str(source.get("url") or "")
                note = web_memory.make(
                    question,
                    title=str(source.get("document") or ""),
                    url=url,
                    source=_host_of(url),
                    snippet=str(source.get("text") or ""),
                    answer=str(answer.get("answer") or ""),
                )
                notes = web_memory.remember(notes, note)
            accounts.store.set_record(user, "web_notes", {"notes": notes})
        except Exception:  # noqa: BLE001 - a page that cannot be kept is still an answer
            return

    def _host_of(url: str) -> str:
        """The name of the site a page is on, for the note that keeps it."""

        if not url:
            return "the open web"
        host = urllib.parse.urlparse(url).netloc
        return host or "the open web"

    if WEB_DIR.exists():
        app.mount("/static", StaticFiles(directory=str(WEB_DIR)), name="static")

    @app.middleware("http")
    async def _the_door_is_locked(request, call_next):
        """A service that is exposed is behind a password.

        On this machine there is no password and nothing to do -- the
        service listens on the loopback address and nothing outside it
        can be reached.  When one is set, every answer, every upload
        and every change to the settings is behind it, and a request
        that does not carry it is refused with a 401 and a sentence
        saying what is needed.

        The page itself, the files it loads and the health check are
        not behind it: without them there is nothing to ask the
        password with, and a monitoring check has to be able to ask
        whether the service is alive.
        """

        from . import access

        refused = access.why_the_browser_request_is_refused(request, settings.access_password)
        if refused:
            return JSONResponse({"detail": refused}, status_code=403)

        if not access.the_request_is_allowed(request, settings.access_password):
            return JSONResponse(
                {
                    "detail": (
                        "This service is behind a password. Give it in the "
                        + access.HEADER
                        + " header, or in the "
                        + access.COOKIE
                        + " cookie."
                    )
                },
                status_code=401,
            )
        return await call_next(request)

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

    @app.get("/access")
    def access_state(request: Request) -> dict[str, Any]:
        """Is this service behind a password, and has this one been let in?

        The page asks this first.  When the service is on this machine
        the answer is no, and the page behaves exactly as it always
        has.  When it is on a LAN the answer is yes, and the page asks
        for the password before it does anything else.

        The answer is about **this request**, not about the service: a
        browser that has already been let in -- it carries the cookie --
        is told there is nothing to do, so a page that reloads after the
        password was given does not ask for it again.
        """

        from . import access

        return {
            "needed": not access.the_request_carries_the_password(
                request, settings.access_password
            ),
            "header": access.HEADER,
            "cookie": access.COOKIE,
        }

    @app.post("/access")
    def unlock(request: Request) -> Response:
        """Let a browser in, and give it a cookie that says so.

        The page asks for the password once.  It is sent here, and if it
        is right the browser is given a cookie that carries the answer
        for the next half hour -- so the password is typed once rather
        than once per question.

        The password is never put in the cookie and never sent back to
        the browser: what the browser gets is the fact that it was let
        in.  A cookie that carried the password would be a password
        written on a piece of paper that everybody can pick up.
        """

        from . import access

        given = request.headers.get(access.HEADER, "")
        if not access.password_is_right(given, settings.access_password):
            return JSONResponse(
                {"detail": "That is not the password for this service."},
                status_code=401,
            )

        response = Response(status_code=204)
        response.set_cookie(
            access.COOKIE,
            access.the_token_for(settings.access_password),
            httponly=True,
            samesite="lax",
            max_age=30 * 60,
            path="/",
        )
        return response

    @app.post("/chat")
    def chat(payload: ChatRequest, request: Request) -> StreamingResponse:
        """Answer a question as a stream of events.

        The order matters.  ``meta`` carries the sources the assistant
        read, and it arrives before a single token of the answer, so the
        student can see the evidence while the answer is being written.
        """

        # A student who has just taught it something and asks about it
        # straight away would otherwise be answered from the old index.
        #
        # The wait is **short**.  It used to be a minute, and the
        # rebuild it was waiting for took half a minute -- the exam
        # routines are PDFs and a PDF is read by OCR -- and a rebuild
        # was started by every message that arrived in a group chat.
        # So the index was almost always being rebuilt, and every
        # question the student asked waited a minute for a rebuild
        # that a message had started.
        #
        # So the rebuild is made cheap (the text of a document is kept
        # between builds) and the wait is made short: a question is
        # answered from the index that is already there -- the one the
        # student was looking at a moment ago -- and the student is
        # told when the index is behind.
        from ..knowledge import reindex_status, wait_for_reindex

        if reindex_status().get("running"):
            wait_for_reindex(timeout=float(settings.reindex_wait_seconds))
        assistant = _assistant()
        sessions: ConversationStore = state["sessions"]
        user = accounts.current_user(request)
        # A signed-in student's conversation belongs to their account.
        # The session id the browser sends is only used when nobody is
        # signed in.
        key = accounts.conversation_key(user, payload.session_id)
        conversation = _conversation_for(user, payload.session_id)

        if payload.replace and conversation.turns:
            # "Ask again" replaces the last turn rather than adding a
            # duplicate of it to the context.
            conversation.turns.pop()

        question = (payload.question or "").strip()

        # The student's own words are read through the shorthand they
        # taught before anything else happens.  "hw much is due" reaches
        # the command that answers "how much is due" because the student
        # taught PUPA that "hw" means "homework" -- and the question as
        # they typed it is still what is remembered in the thread.
        spoken = question
        memory = _talking_memory(user)
        if memory is not None:
            try:
                spoken = memory.expand(question)
            except Exception:  # noqa: BLE001 - a memory that cannot be read changes nothing
                spoken = question

        # "Give the reply in English" is not a new question: it is the
        # **last** question, asked again in the other language.  It used
        # to be refused with "I could not find that in the Presidency
        # University documents I have" -- the one answer that helps
        # nobody.
        replay = bilingual.replay_language(spoken)
        language = ""
        again = False
        correction = False
        pushback = False
        # The question before this one, and the answer it was given.  A
        # question that points at that answer -- "when?" -- is answered
        # in the light of it.
        previous = ""
        last = None
        # The student's own words, when they are saying that the last
        # answer was wrong.  They travel with the question that is
        # asked again, so the answer can say what it disagrees with
        # instead of quietly writing the same answer a second time.
        objection = ""
        if conversation.turns:
            last = conversation.turns[-1]
            previous = last.question
            if replay and previous.strip() and previous.strip() != spoken.strip():
                language = replay
                spoken = previous
                again = True
            elif is_correction(spoken, last.question, last.answer):
                # The student is saying that the last answer was
                # wrong.  The last question is asked again -- and if
                # that question was a command, the command is done
                # again, so the answer is the command's answer and not
                # a model's reading of it.
                # A student who says "that is wrong" is objecting to
                # the answer they were given.  The answer to that is
                # the whole of it, and not the preview of it.
                pushback = scope.is_a_pushback(spoken)
                # The student's own words are kept, so the answer can
                # say what it disagrees with instead of quietly writing
                # the same answer a second time.
                objection = spoken
                spoken = previous
                again = True
                correction = True

        # A lesson is not a question.  "Remember that hw means homework"
        # is answered by remembering it, not by a model.
        taught = _taught_phrase(question)
        forgotten = _forgotten_phrase(question)

        # Three more things that are not questions either: a fact about
        # the student herself, a reminder she asks for, and a request for
        # a surprise.  Each is answered in code, because each is a thing
        # to *do*, and a model asked to do it would only be guessing.
        from .. import profile as profile_api
        from .. import reminders as reminders_api

        taught_fact = profile_api.taught_fact(question)
        forgotten_fact = profile_api.forgotten_fact(question)
        reminder_asked = reminders_api.asked_for(question)
        surprise_asked = bool(_SURPRISE_RE.match(question or ""))

        def events() -> Iterator[str]:
            question_at = datetime.datetime.now(datetime.timezone.utc).isoformat(
                timespec="seconds"
            )
            # A fact about the student comes before a word lesson,
            # because "forget my name" is about the student and "forget
            # hw" is about a word, and the two are told apart by what
            # they name rather than by which verb was used.
            if taught_fact or forgotten_fact:
                yield from _answer_a_fact(user, taught_fact, forgotten_fact)
                return
            if taught or forgotten:
                yield from _answer_a_lesson(user, memory, taught, forgotten)
                return
            if reminder_asked:
                yield from _answer_a_reminder(user, reminder_asked)
                return
            if surprise_asked:
                yield from _answer_a_surprise(user)
                return
            if correction:
                # The last answer was a command's, and the student is
                # saying it was wrong.  The command is done again.
                #
                # "What assignments do I have?" was answered with a
                # list that held the lectures as well, and "these are
                # lectures not assignments" was the student saying so.
                # The answer is the command's answer, made again.
                from .. import commands

                command = commands.match(spoken)
                if command is not None:
                    try:
                        records = (
                            accounts.resolver(user).command_records()
                            if user is not None
                            else _empty_records()
                        )
                    except Exception as error:  # noqa: BLE001 - said to the student
                        records = None
                        failure = str(error)
                    if records is not None:
                        # A pushback on a list is answered with the
                        # whole of it: the lines that were on the
                        # screen are a preview, and what the student is
                        # objecting to is most often what the preview
                        # left out.
                        if pushback and command.full is not None:
                            result = command.full(records)
                        else:
                            result = command.run(records, spoken)
                        sources = [
                            {
                                "label": result.source or "your own record",
                                "document": result.title,
                                "snippet": "",
                                "authority": "personal",
                            }
                        ]
                        answer = {
                            "question": spoken,
                            "answer": result.text,
                            "sources": sources,
                            "citations": {},
                            "refused": False,
                            "personal": True,
                        }
                        conversation.add(spoken, result.text, False, sources, question_at=question_at)
                        _remember_conversation(user, payload.session_id, conversation)
                        yield _sse("meta", {"sources": sources})
                        yield _sse("done", {"answer": answer})
                        return
                    yield from _answer_events(
                        f"Your own record could not be read: {failure}"
                    )
                    return

            # A question that points at the answer before it -- "when?",
            # "why?" -- cannot be answered by anybody on its own.  The
            # model is asked to write the full question, and that is the
            # question that is asked.  The student still sees the words
            # they wrote: the tailoring is behind the answer.
            #
            # When the model cannot write it, the student's own words
            # are asked, with the thread behind them.
            working = spoken
            if previous and scope.is_a_follow_up(question):
                from .. import tailor

                written = tailor.the_full_question(
                    tailor.the_model(settings),
                    question,
                    previous,
                    str(last.answer or "") if last is not None else "",
                )
                # The student's own words are the question they asked.
                # When the model cannot write the full question -- no
                # model, an error, a reply that cannot be read -- the
                # question before it is **not** asked again: the
                # student asked this, and answering the earlier
                # question instead looks like they were not heard.
                # "Why?" with the answer before it is enough for the
                # retriever and the model to answer from the thread.
                working = written or question

            # The personal evidence is collected here, inside the
            # generator, so the response starts immediately and the
            # student sees the sources before the answer is written.
            personal = _personal_context(
                request, working, [turn.question for turn in conversation.turns]
            )
            for event in assistant.ask_stream(
                working,
                top_k=payload.top_k,
                history=conversation,
                personal=personal,
                language=language,
                again=again,
                objection=objection,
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
                    rebuilding = _the_index_is_being_rebuilt()
                    if rebuilding:
                        answer["warnings"] = list(answer.get("warnings") or []) + [
                            rebuilding
                        ]
                    conversation.add(
                        spoken if again else question,
                        str(answer.get("answer", "")),
                        bool(answer.get("refused", False)),
                        list(answer.get("sources") or []),
                        question_at=question_at,
                    )
                    # A signed-in student's chat is written to their
                    # account as it happens, so the thread is there when
                    # they come back and the sidebar survives a restart
                    # of the service.
                    # A chat that was deleted while its answer was being
                    # written is not written back: the student asked for
                    # it to go, and the answer put it in the list again.
                    if not sessions.holds(key, conversation):
                        continue
                    _remember_conversation(user, payload.session_id, conversation)
                    # The pages the web gave for this answer are kept, so
                    # that the next time this question comes the page is
                    # read again instead of searched for again.
                    _remember_the_web(user, spoken, answer)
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
        """The turns of one conversation, so the browser can restore it.

        A signed-in student's conversation is read from their account, so
        the thread they open after the service has restarted is the thread
        they left.  A conversation nobody has signed in to is still served
        from memory, because there is nobody to own it on disk.
        """

        user = accounts.current_user(request)
        conversation = _conversation_for(user, session_id)
        return {"turns": [turn.to_dict() for turn in conversation.turns]}

    @app.delete("/chat/history")
    def delete_chat(request: Request, session_id: str = "default") -> dict[str, Any]:
        """Forget one conversation.

        The conversation is dropped from the server's memory and, for a
        signed-in student, from their account as well.  Only the caller's
        own conversation can be reached, because the key carries the
        signed-in account.
        """

        user = accounts.current_user(request)
        key = accounts.conversation_key(user, session_id)
        state["sessions"].reset(key)
        if user is not None:
            accounts.store.delete_conversation(user, session_id)
        return {"deleted": True, "session_id": session_id}

    @app.get("/chat/conversations")
    def list_conversations(request: Request) -> dict[str, Any]:
        """The signed-in student's conversations, newest first.

        This is the list the sidebar shows.  It comes from the account,
        not from the browser, so it is the same on another machine and
        the same after the service has been restarted.  Signed out there
        is nobody to own a list, and the browser keeps its own.
        """

        user = accounts.current_user(request)
        if user is None:
            return {"conversations": []}
        return {"conversations": accounts.store.list_conversations(user)}

    @app.delete("/chat/conversations/{session_id}")
    def delete_one_conversation(request: Request, session_id: str) -> dict[str, Any]:
        """Forget one conversation of the signed-in student, for good."""

        user = accounts.current_user(request)
        if user is None:
            return {"deleted": False, "id": session_id}
        accounts.store.delete_conversation(user, session_id)
        state["sessions"].reset(accounts.conversation_key(user, session_id))
        return {"deleted": True, "id": session_id}

    @app.delete("/chat/conversations")
    def delete_every_conversation(request: Request) -> dict[str, Any]:
        """Forget every conversation of the signed-in student, for good."""

        user = accounts.current_user(request)
        if user is None:
            return {"deleted": 0}
        count = accounts.store.delete_conversations(user)
        state["sessions"].reset(accounts.conversation_key(user, ""))
        return {"deleted": count}

    # ------------------------------------------------------------------
    # what the student has taught it
    # ------------------------------------------------------------------

    def _drop_cached_index() -> None:
        """Forget the loaded index so the next question reads the new one."""

        state["generation"] += 1
        state["assistant"] = None
        state["retriever"] = None

    from ..knowledge import on_reindex as _on_reindex

    _on_reindex(_drop_cached_index)

    # ------------------------------------------------------------------
    # which language model answers
    # ------------------------------------------------------------------

    @app.get("/settings/llm")
    def llm_get() -> dict[str, Any]:
        return llm_settings.status(settings)

    @app.put("/settings/llm")
    def llm_put(payload: LLMKeyRequest) -> dict[str, Any]:
        """Save a Gemini API key pasted into the page, and start using it.

        The key is tried once against Google before it is kept, so a
        mistyped key is refused here and not discovered as an empty
        answer later.  Google issues two shapes of key -- the older
        ``AIza...`` one and the newer ``AQ....`` one -- and both are
        accepted; a key that arrives with the invisible byte order mark
        a Windows editor adds is cleaned up rather than refused.
        """

        key = llm_settings.normalize_key(payload.api_key or "")
        if len(key) < 20 or any(ch.isspace() for ch in key):
            raise HTTPException(
                status_code=400,
                detail=(
                    "That does not look like a Gemini API key. Copy the whole key "
                    "from Google AI Studio -- it starts with AIza or AQ."
                ),
            )
        from ..llm.http_providers import GeminiProvider

        check = GeminiProvider(model=settings.llm_model, api_key=key).generate(
            "Reply with the single word: ok", max_tokens=16
        )
        if not check.ok:
            raise HTTPException(
                status_code=400,
                detail="Google did not accept that key: " + (check.error or "no reason given")[:200],
            )
        llm_settings.save_key(settings, key)
        _drop_cached_index()
        return {"saved": True, "key_kind": llm_settings.key_kind(key), **llm_settings.status(settings)}

    @app.delete("/settings/llm")
    def llm_delete() -> dict[str, Any]:
        llm_settings.clear_key(settings)
        _drop_cached_index()
        return {"removed": True, **llm_settings.status(settings)}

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
    def api_root(request: Request) -> dict[str, Any]:
        return {
            "name": APP_NAME,
            "version": __version__,
            "mode": "local corpus, Gemini",
            # **Where this service lives.**  A student with more than one
            # copy on the machine cannot tell them apart from the page
            # alone -- the page is the same in all of them -- and signing
            # in to the wrong one gives an account that is not their own.
            # So the service says which folder it is, and the interface
            # shows it.
            "where": {
                "root": str(settings.root),
                "port": request.url.port,
            },
            "endpoints": [
                "/", "/chat", "/ask", "/search", "/health", "/corpus",
                "/signup", "/login", "/logout", "/me",
                "/me/connectors", "/personal/summary", "/personal/links",
                "/api/commands", "/api/commands/run",
                "/api/voice", "/api/voice/speak",
            ],
        }

    # -- the phone link -------------------------------------------------
    # The QR code that links a student's own phone, so that their
    # WhatsApp groups become a source the assistant reads.
    #
    # It is behind the sign-in because the QR *is* the student's WhatsApp
    # identity: anybody who saw it could link their own account to this
    # machine.  The session it creates is kept encrypted, and it never
    # goes to the browser -- the browser gets a picture of a code and a
    # word about its state.

    @app.get("/api/whatsapp/link")
    def whatsapp_link_status(request: Request) -> dict[str, Any]:
        """What the interface shows about the linked phone."""

        user = accounts.require_user(request)
        status = accounts.whatsapp_link.status()
        payload = status.to_dict()
        # Whose phone it is.  The link belongs to an account, and the
        # panel has to say so: a phone that is linked to somebody else
        # is not this student's phone, however connected it looks.
        owner = accounts.store.phone_owner()
        payload["owner"] = owner.email if owner is not None else ""
        payload["mine"] = bool(owner is not None and owner.id == user.id)
        return payload

    @app.post("/api/whatsapp/link")
    def whatsapp_link_start(request: Request) -> dict[str, Any]:
        """Start the bridge, so that a QR code appears.

        The phone is recorded against the account that asked for it.
        That is what makes the link follow the account from one copy of
        CAMPUS.PU to the next, and what says whose messages the ones on
        the phone are.
        """

        user = accounts.require_user(request)
        # The bridge is started and the answer comes straight back.  The
        # code arrives ten seconds or so later -- the bridge loads a heavy
        # library before it says anything -- and a request that waited
        # for it would look broken to the student pressing the button.
        # The panel asks again every two and a half seconds instead.
        status = accounts.whatsapp_link.start(wait_for_code=False)
        if status.state not in ("not-installed", "error"):
            accounts.store.link_phone(
                user,
                account=status.phone,
                extra={"state": status.state},
            )
        return status.to_dict()

    @app.delete("/api/whatsapp/link")
    def whatsapp_link_unlink(request: Request) -> dict[str, Any]:
        """Forget the phone.  The session goes with it."""

        user = accounts.require_user(request)
        status = accounts.whatsapp_link.unlink()
        accounts.store.unlink_phone(user)
        return status.to_dict()

    @app.post("/api/whatsapp/history")
    def whatsapp_pull_history(request: Request) -> dict[str, Any]:
        """Ask the phone for the whole history of its chats again.

        WhatsApp pushes the conversations of a phone to a device that is
        newly paired, so this forgets the session and shows a fresh code:
        the student scans it once more, and the groups' earlier messages
        come in with it.
        """

        accounts.require_user(request)
        status = accounts.whatsapp_link.pull_history()
        return status.to_dict()

    # -- the commands ----------------------------------------------------
    # The things the student can tell Megha to do.  These are not
    # questions, so they do not go through the model: the data is read
    # from the student's own connected services and the wording is
    # written in code, which is both faster and more exact than asking a
    # language model to describe a list of due dates.
    #
    # The trigger can be a name ("missing") or the line the student
    # typed ("what have I missed so far?"), so the same thing happens
    # whichever way the student asks for it.

    @app.get("/api/commands")
    def commands_catalogue() -> dict[str, Any]:
        """The commands the interface offers."""

        from .. import commands

        return {"commands": commands.catalogue()}

    @app.post("/api/commands/run")
    def commands_run(request: Request, payload: CommandRequest) -> dict[str, Any]:
        """Run one command.

        When the text does not ask for a command, the answer says so
        (``matched`` is false) and the interface asks the question the
        ordinary way instead.
        """

        from .. import commands

        command = None
        name = (payload.command or "").strip().lower()
        if name:
            command = commands.BY_NAME.get(name)
        elif payload.text:
            command = commands.match(payload.text)
        if command is None:
            # The line did not match a command, but it may still have been
            # meant as one.  The student is told what PUPA thought they
            # meant, so that "I did not understand" is never the end of
            # the road.
            tried = (payload.text or payload.question or "").strip()
            suggestion = ""
            alternatives: list[dict[str, Any]] = []
            if tried:
                from .. import suggest as suggest_api

                suggestion = suggest_api.message(tried)
                alternatives = [
                    item.to_dict() for item in suggest_api.suggest(tried)
                ]
            return {
                "matched": False,
                "command": "",
                "title": "",
                "text": "",
                "source": "",
                "link": "",
                "notes": [],
                "suggestion": suggestion,
                "alternatives": alternatives,
            }

        user = accounts.current_user(request)
        if user is None and not command.public:
            return {
                "matched": True,
                "command": command.name,
                "signed_out": True,
                "title": command.title,
                "text": (
                    "This one is about your own account, so it needs you to be "
                    "signed in. Sign in and ask me again -- I will read it "
                    "from your own Classroom, your calendar and your phone."
                ),
                "source": "",
                "link": "",
                "notes": [],
            }

        try:
            records = (
                accounts.resolver(user).command_records()
                if user is not None
                else _empty_records()
            )
        except Exception as error:  # noqa: BLE001 - reported to the student
            return {
                "matched": True,
                "command": command.name,
                "signed_out": False,
                "title": command.title,
                "text": f"Your own record could not be read: {error}",
                "source": "",
                "link": "",
                "notes": [],
            }

        # The line the student typed is handed to the command: a command
        # that is asked about something -- "everything about CSE401" --
        # finds the subject of the request in it.
        question_at = datetime.datetime.now(datetime.timezone.utc).isoformat(
            timespec="seconds"
        )
        result = command.run(records, (payload.text or payload.question or "").strip())

        # The command is part of the conversation too: the student asked
        # for it, and the thread they come back to has to show what it
        # said.  A command that is not remembered is a command that
        # vanishes when the page is reloaded.
        conversation = state["sessions"].get(
            accounts.conversation_key(user, payload.session_id)
        )
        conversation.add(
            (payload.question or payload.text or command.title).strip(),
            result.text,
            False,
            [
                {
                    "label": result.source or "your own record",
                    "document": result.title,
                    "snippet": "",
                    "authority": "personal",
                }
            ],
            question_at=question_at,
        )
        _remember_conversation(user, payload.session_id, conversation)

        return {
            "matched": True,
            "command": command.name,
            "signed_out": False,
            "title": result.title,
            "text": result.text,
            "source": result.source,
            "link": result.link,
            "notes": list(result.notes),
        }

    @app.get("/api/commands/notices")
    def commands_notices(request: Request) -> dict[str, Any]:
        """What is new since PUPA last looked.

        The page asks for this every minute and a half.  A notice is
        given once, so the same deadline is not announced twice, and the
        page has something to say only when something has changed.
        """

        user = accounts.current_user(request)
        if user is None:
            return {"notices": [], "signed_out": True}
        try:
            found = accounts.resolver(user).notices()
        except Exception:  # noqa: BLE001 - a fault is not a notice
            found = []
        # A notice with no address of its own still opens something: the
        # panel, where the thing it is about is on the list.  A notice
        # the student cannot open is a notice the student has to go and
        # look for.
        panel = str(request.base_url).rstrip("/") + "/#pupa"
        for notice in found:
            if not str(notice.get("url") or "").strip():
                notice["url"] = panel
        return {"notices": found, "signed_out": False}

    # -- the student's own way of speaking --------------------------------

    @app.get("/api/memory")
    def memory_summary(request: Request) -> dict[str, Any]:
        """What the assistant has learned about this student's words."""

        user = accounts.current_user(request)
        if user is None:
            return {"phrases": [], "signed_out": True}
        memory = _talking_memory(user)
        if memory is None:
            return {"phrases": [], "signed_out": False}
        return {"phrases": memory.summary(), "signed_out": False}

    @app.post("/api/memory")
    def memory_learn(request: Request, payload: MemoryRequest) -> dict[str, Any]:
        """Teach the assistant what a phrase means.

        This is how a student says "from now on, when I say 'hw', I mean
        'homework'".  The words are kept with their account and used on
        every message from then on.
        """

        user = accounts.current_user(request)
        if user is None:
            raise HTTPException(
                status_code=401, detail="Sign in to teach the assistant your words."
            )
        phrase = (payload.phrase or "").strip()
        expansion = (payload.expansion or "").strip()
        if not phrase or not expansion:
            raise HTTPException(
                status_code=400,
                detail="A phrase and what it means are both needed.",
            )
        memory = _talking_memory(user)
        if memory is None:
            raise HTTPException(
                status_code=500, detail="Your own words could not be kept on this machine."
            )
        learned = memory.remember(phrase, expansion)
        return {
            "phrase": learned.phrase,
            "expansion": learned.expansion,
            "count": learned.count,
            "phrases": memory.summary(),
        }

    @app.delete("/api/memory")
    def memory_clear(request: Request, phrase: str = "") -> dict[str, Any]:
        """Forget one phrase the student has taught, or all of them.

        One at a time is the usual way round: a student who has taught
        PUPA three words does not want to lose the other two because one
        of them was a typo.
        """

        user = accounts.current_user(request)
        if user is None:
            return {"phrases": [], "signed_out": True}
        memory = _talking_memory(user)
        if memory is None:
            return {"phrases": [], "signed_out": False}
        if phrase.strip():
            memory.forget(phrase.strip())
        else:
            memory.clear()
        return {"phrases": memory.summary(), "signed_out": False}

    # -- what PUPA knows about the student --------------------------------

    @app.get("/api/profile")
    def profile_summary(request: Request) -> dict[str, Any]:
        """What the student has told PUPA about herself."""

        user = accounts.current_user(request)
        if user is None:
            return {"facts": [], "signed_out": True, "description": ""}
        profile = _profile(user)
        if profile is None:
            return {"facts": [], "signed_out": False, "description": ""}
        return {
            "facts": profile.summary(),
            "description": profile.describe(),
            "signed_out": False,
        }

    @app.post("/api/profile")
    def profile_learn(request: Request, payload: ProfileRequest) -> dict[str, Any]:
        """Keep one fact about the student.

        "my name is Rasel" is the whole of it: the sentence names the
        fact and gives its value, and PUPA files it under the name the
        sentence implies.
        """

        from ..profile import fact_from

        user = accounts.current_user(request)
        if user is None:
            raise HTTPException(
                status_code=401, detail="Sign in and I will keep that with your account."
            )
        found = fact_from(payload.fact or "")
        if not found:
            raise HTTPException(
                status_code=400,
                detail=(
                    "Tell me what it is about -- \"my name is Rasel\" -- and I "
                    "will keep it."
                ),
            )
        profile = _profile(user)
        if profile is None:
            raise HTTPException(
                status_code=500, detail="Your own record could not be kept on this machine."
            )
        learned = profile.remember(found[0], found[1])
        return {
            "key": learned.key,
            "value": learned.value,
            "facts": profile.summary(),
            "description": profile.describe(),
        }

    @app.delete("/api/profile")
    def profile_forget(request: Request, key: str = "") -> dict[str, Any]:
        """Take one fact back, or all of them."""

        user = accounts.current_user(request)
        if user is None:
            return {"facts": [], "signed_out": True}
        profile = _profile(user)
        if profile is None:
            return {"facts": [], "signed_out": False}
        if key.strip():
            profile.forget(key.strip().lower())
        else:
            profile.clear()
        return {
            "facts": profile.summary(),
            "description": profile.describe(),
            "signed_out": False,
        }

    # -- the reminders ----------------------------------------------------

    @app.get("/api/reminders")
    def reminders_list(request: Request) -> dict[str, Any]:
        """The reminders the student has asked for."""

        user = accounts.current_user(request)
        if user is None:
            return {"reminders": [], "signed_out": True}
        store = _reminder_store(user)
        if store is None:
            return {"reminders": [], "signed_out": False}
        return {
            "reminders": [item.to_dict() for item in store.all()],
            "signed_out": False,
        }

    @app.post("/api/reminders")
    def reminders_add(request: Request, payload: ReminderRequest) -> dict[str, Any]:
        """Set a reminder.

        The time is read out of the student's own words, and a line with
        no time in it is refused rather than guessed at: a reminder that
        fires at the wrong moment is worse than no reminder at all.
        """

        from .. import reminders as reminders_api

        user = accounts.current_user(request)
        if user is None:
            raise HTTPException(
                status_code=401, detail="Sign in and I will keep the reminder with your account."
            )
        text = (payload.text or "").strip()
        when = (payload.when or "").strip()
        if not text:
            raise HTTPException(
                status_code=400, detail="Tell me what to remind you about."
            )
        moment = reminders_api.parse_when(when) if when else None
        if moment is None:
            raise HTTPException(
                status_code=400,
                detail=(
                    "Tell me when -- \"tomorrow at 11\", \"in two hours\", "
                    "\"tonight\" -- and I will set it."
                ),
            )
        store = _reminder_store(user)
        if store is None:
            raise HTTPException(
                status_code=500, detail="Your reminders could not be kept on this machine."
            )
        reminder = store.add(text, moment)
        return {
            "reminder": reminder.to_dict(),
            "reminders": [item.to_dict() for item in store.all()],
        }

    @app.delete("/api/reminders/{reminder_id}")
    def reminders_remove(request: Request, reminder_id: str) -> dict[str, Any]:
        """Take one reminder away."""

        user = accounts.current_user(request)
        if user is None:
            return {"removed": False, "signed_out": True}
        store = _reminder_store(user)
        if store is None:
            return {"removed": False, "signed_out": False}
        removed = store.remove(reminder_id)
        return {
            "removed": removed,
            "reminders": [item.to_dict() for item in store.all()],
            "signed_out": False,
        }

    @app.delete("/api/reminders")
    def reminders_clear(request: Request) -> dict[str, Any]:
        """Take every reminder away."""

        user = accounts.current_user(request)
        if user is None:
            return {"reminders": [], "signed_out": True}
        store = _reminder_store(user)
        if store is not None:
            store.clear()
        return {"reminders": [], "signed_out": False}

    # -- what matters -----------------------------------------------------

    @app.get("/api/important")
    def important_items(request: Request) -> dict[str, Any]:
        """The things worth the student's attention, and why they are there.

        Every item says why it was picked out, because a student told
        that something matters is entitled to ask why.
        """

        user = accounts.current_user(request)
        if user is None:
            return {"items": [], "signed_out": True}
        try:
            records = accounts.resolver(user).command_records()
        except Exception:  # noqa: BLE001 - a record that cannot be read says nothing
            return {"items": [], "signed_out": False}
        return {"items": records.important, "signed_out": False}

    # -- the surprise -----------------------------------------------------

    @app.get("/api/pupa/surprise")
    def pupa_surprise(request: Request, fresh: bool = False) -> dict[str, Any]:
        """The small thing PUPA does on her own.

        It is said once a day.  A surprise that comes every minute is a
        noise, and a student who has to read past it stops reading the
        panel at all.

        ``fresh`` is the student asking for one -- "@pupa surprise" --
        and that one does not use up the day's.
        """

        user = accounts.current_user(request)
        if user is None:
            return {"available": False, "reason": "Sign in and I will have something for you."}

        stored: dict[str, Any] = {}
        try:
            stored = accounts.store.get_record(user, "pupa_surprise") or {}
        except Exception:  # noqa: BLE001 - no record means the first surprise is due
            stored = {}

        last = float(stored.get("at") or 0.0)
        if not fresh and time.time() - last < _SURPRISE_PERIOD:
            return {
                "available": False,
                "reason": "I have already done something for you today.",
                "next": last + _SURPRISE_PERIOD,
            }

        found = _make_surprise(user, str(stored.get("kind") or ""))
        if not fresh:
            # The day's own surprise is marked, so that the next poll
            # finds nothing new and the student is not shown it twice.
            try:
                accounts.store.set_record(
                    user, "pupa_surprise", {"at": time.time(), "kind": found.kind}
                )
            except Exception:  # noqa: BLE001 - a surprise that cannot be kept is a repeat
                pass
        return {"available": True, "surprise": found.to_dict()}

    @app.get("/api/pupa/panel")
    def pupa_panel(request: Request) -> dict[str, Any]:
        """Everything PUPA holds about this student, in one answer.

        The page asks for this once, and draws one panel out of it: what
        she knows about the student, the reminders that are waiting, what
        matters right now, and the earlier chats.  One call keeps the
        panel and the page from disagreeing about any of it.
        """

        user = accounts.current_user(request)
        if user is None:
            return {
                "profile": [],
                "reminders": [],
                "important": [],
                "chats": [],
                "signed_out": True,
            }

        profile = _profile(user)
        store = _reminder_store(user)
        records = None
        try:
            records = accounts.resolver(user).command_records()
        except Exception:  # noqa: BLE001 - the panel still shows what it has
            records = None

        chats: list[dict[str, Any]] = []
        try:
            chats = accounts.store.list_conversations(user)
        except Exception:  # noqa: BLE001 - no chats if they cannot be read
            chats = []

        return {
            "profile": profile.summary() if profile is not None else [],
            "description": profile.describe() if profile is not None else "",
            "reminders": [item.to_dict() for item in store.all()] if store is not None else [],
            "important": list(records.important) if records is not None else [],
            "chats": chats,
            "signed_out": False,
        }

    @app.get("/api/pupa/capabilities")
    def pupa_capabilities() -> dict[str, Any]:
        """What PUPA can answer, and what she can do.

        The page asks for this once and draws one list out of it: the
        questions about the student's own record, the questions about
        the university, and the commands.  The commands are read from
        the command catalogue rather than written out a second time, so
        the two lists cannot disagree about what PUPA can do.
        """

        from .. import capabilities as capabilities_api
        from .. import commands as commands_api

        groups = capabilities_api.groups()
        groups.append(
            {
                "key": "commands",
                "title": "Things she can do",
                "blurb": (
                    "These are done from your own connections, and the "
                    "words are written by the service rather than by a "
                    "model."
                ),
                "items": [
                    {
                        "title": command.title,
                        "question": (
                            command.phrases[0] if command.phrases else command.name
                        ),
                        "command": command.name,
                        "needs_account": not command.public,
                        "needs_connection": False,
                    }
                    for command in commands_api.COMMANDS
                    if command.name != "help"
                ],
            }
        )
        return {"groups": groups, "tips": capabilities_api.tips()}

    @app.get("/api/pupa/cached")
    def pupa_cached(request: Request) -> dict[str, Any]:
        """What this account has cached, and what it has attached.

        Two different things, and the student is allowed to remove
        either one:

        * the **cached** records -- the classroom, the calendar, the
          pages, the posts, the notices -- which are copies of things
          that live somewhere else;
        * the **attached** accounts -- the credentials -- which are the
          thing that is allowed to fetch those copies again.

        Emptying a cache removes what is stored.  Removing an
        attachment stops it filling up again.  The two are kept apart
        here so that a student can do one without doing the other.
        """

        user = accounts.current_user(request)
        if user is None:
            return {"cached": [], "attached": [], "signed_out": True}
        store = accounts.store
        cached: list[dict[str, Any]] = []
        for record in store.list_records(user):
            key = record["key"]
            title, detail = _CACHED_SOURCES.get(key, (key, "a copy of something else"))
            cached.append(
                {
                    "key": key,
                    "title": title,
                    "detail": detail,
                    "count": _record_count(record["payload"]),
                    "fetched_at": record["fetched_at"],
                }
            )
        attached: list[dict[str, Any]] = []
        for name, data in sorted((user.connectors or {}).items()):
            # A Google account can be one of several, and the ones after
            # the first are numbered: "google:2".  The name of a slot is
            # not a thing to show a student, so the title is the title of
            # the connection and the number says which one it is.  The
            # address below says which Gmail it is.
            base, _, number = name.partition(":")
            title = _CONNECTOR_TITLES.get(base, base)
            if number:
                title = "%s (%s)" % (title, number)
            attached.append(
                {
                    "name": name,
                    "title": title,
                    "account": data.get("account", ""),
                    "connected_at": data.get("connected_at", ""),
                }
            )
        return {"cached": cached, "attached": attached, "signed_out": False}

    @app.delete("/api/pupa/cached/{key}")
    def pupa_cached_clear_one(key: str, request: Request) -> dict[str, Any]:
        """Empty one cached record.

        The connection is left alone: a student may want the copy gone
        without giving the account up.  A connected account is read
        again on the next refresh, and the interface says so rather
        than letting the student think the copy is gone for good.
        """

        user = accounts.current_user(request)
        if user is None:
            return {"removed": False, "signed_out": True}
        removed = accounts.store.delete_record(user, key)
        return {"removed": removed, "key": key, "signed_out": False}

    @app.delete("/api/pupa/cached")
    def pupa_cached_clear_all(request: Request) -> dict[str, Any]:
        """Empty every cached record, and keep the connections.

        This is the "clear the cache" button.  What is attached stays
        where it is, because the student asked for the copies to go and
        not for the accounts to go with them.
        """

        user = accounts.current_user(request)
        if user is None:
            return {"removed": 0, "signed_out": True}
        store = accounts.store
        removed = 0
        for record in store.list_records(user):
            if store.delete_record(user, record["key"]):
                removed += 1
        return {"removed": removed, "signed_out": False}

    # -- what PUPA has been doing -----------------------------------------

    @app.get("/api/pupa/announcements")
    def pupa_announcements(request: Request) -> dict[str, Any]:
        """What PUPA has been reading, and what she has learned.

        The page asks for this on a timer.  Everything here is said
        **once**: the counts are kept, and the next time only the growth
        is announced.  An assistant that says "I read 12 assignments"
        every ninety seconds is an assistant nobody reads.
        """

        from .. import announce as announce_api
        from .. import class_links as class_links_api

        user = accounts.current_user(request)
        if user is None:
            return {"announcements": [], "summary": "", "signed_out": True}

        counts: dict[str, dict[str, int]] = {}
        unread: list[str] = []
        important: list[dict[str, Any]] = []
        try:
            resolver = accounts.resolver(user)
            records = resolver.command_records()
            counts = {
                "classroom": {
                    "courses": len(records.courses),
                    "assignments": sum(
                        len(course.get("assignments") or [])
                        for course in records.courses
                    ),
                },
                "calendar": {"events": len(records.events)},
                "whatsapp": {
                    "groups": len(records.groups),
                    "messages": len(records.messages),
                },
            }
            unread = list(records.unread_sources)
            important = list(records.important)
        except Exception:  # noqa: BLE001 - a fault is reported, not hidden
            counts = {}

        # A source that could not be read is marked, so that "no new
        # messages" is never read as "there were no new messages".
        for name in unread:
            key = {
                "Google Classroom": "classroom",
                "Google Calendar": "calendar",
                "WhatsApp": "whatsapp",
            }.get(name, name.lower().replace(" ", "_"))
            counts.setdefault(key, {})["documents"] = -1

        previous: dict[str, dict[str, int]] = {}
        known_important: list[str] = []
        try:
            stored = accounts.store.get_record(user, "pupa_activity") or {}
            previous = stored.get("counts") or {}
            known_important = list(stored.get("important") or [])
        except Exception:  # noqa: BLE001 - no history means everything is new
            previous = {}

        found = announce_api.from_counts(counts, previous)
        found += announce_api.still_connected(counts, previous)

        # A class link that has just arrived: the sheet of a class, the
        # meeting of a class, the Zoom room of a class.  Each is said
        # **once**, and each carries the address, so that the
        # notification can be clicked and the message in the chat is a
        # link and not a line of text.
        known_links = list(stored.get("class_links") or [])
        for item in records.class_links:
            address = str(item.get("url") or "")
            if not address or address in known_links:
                continue
            found.append(
                class_links_api.announcement(class_links_api.ClassLink.from_dict(item))
            )
            known_links.append(address)

        # The things worth the student's attention.  Each is announced
        # once: a deadline two days away is news today and nagging
        # tomorrow.
        said = 0
        for item in important:
            key = str(item.get("key", "") or "")
            if not key or key in known_important:
                continue
            if said >= _IMPORTANT_PER_POLL:
                break
            found.append(announce_api.important_item(item))
            known_important.append(key)
            said += 1

        # A reminder whose moment has come.  It is said once and then it
        # is done, so that the alarm does not go off every minute.
        store = _reminder_store(user)
        if store is not None:
            try:
                for reminder in store.due():
                    found.append(announce_api.due_reminder(reminder))
                    store.complete(reminder.id)
            except Exception:  # noqa: BLE001 - a reminder that cannot be read says nothing
                pass

        try:
            accounts.store.set_record(
                user,
                "pupa_activity",
                {
                    "counts": counts,
                    "important": known_important,
                    "class_links": known_links,
                    "_fetched_at": time.time(),
                },
            )
        except Exception:  # noqa: BLE001 - a count that cannot be kept is only a repeat
            pass

        return {
            "announcements": [item.to_dict() for item in found],
            "summary": announce_api.summary(counts),
            "signed_out": False,
        }

    @app.get("/api/pupa/status")
    def pupa_status(request: Request) -> dict[str, Any]:
        """What PUPA knows right now, in one line, for the panel."""

        from .. import announce as announce_api

        user = accounts.current_user(request)
        if user is None:
            return {"summary": "", "signed_out": True}
        counts: dict[str, dict[str, int]] = {}
        try:
            records = accounts.resolver(user).command_records()
            counts = {
                "classroom": {
                    "courses": len(records.courses),
                    "assignments": sum(
                        len(course.get("assignments") or [])
                        for course in records.courses
                    ),
                },
                "calendar": {"events": len(records.events)},
                "whatsapp": {
                    "groups": len(records.groups),
                    "messages": len(records.messages),
                },
            }
        except Exception:  # noqa: BLE001 - a fault is reported, not hidden
            counts = {}
        return {"summary": announce_api.summary(counts), "signed_out": False}

    # -- what the student might have meant, and what to offer next -------

    @app.post("/api/suggest")
    def suggest_command(request: Request, payload: SuggestRequest) -> dict[str, Any]:
        """What the student probably meant by a line that was not a command.

        This is the "did you mean" that makes a wrong command a small
        mistake rather than a dead end.  The answer is a list of the
        commands the line is closest to, and each one carries the
        phrase the student would type to get it.
        """

        from .. import suggest as suggest_api
        from .. import tailor

        text = (payload.text or "").strip()
        user = accounts.current_user(request)

        # The model is given the student's own record, so the question
        # it writes is a question for this student and not a question
        # for anybody.
        context = ""
        if user is not None:
            try:
                records = accounts.resolver(user).command_records()
            except Exception:  # noqa: BLE001 - the offer is a nicety, not a service
                records = None
            if records is not None:
                context = tailor.the_context(records)

        model = tailor.the_model(settings)
        # The strip above the composer is asked while the student types,
        # and it is given less time and a shorter line: a fragment of a
        # word is not a question to be tailored.
        if payload.live and len(text) < tailor.LIVE_MINIMUM:
            model = None
        elif payload.live and model is not None:
            model.timeout = tailor.LIVE_TIMEOUT_SECONDS

        written = tailor.offers(model, text, context)
        if written:
            return {
                "suggestion": tailor.the_message(text, written),
                "alternatives": [offer.to_dict() for offer in written],
                "signed_out": user is None,
            }

        found = suggest_api.suggest(text)
        return {
            "suggestion": suggest_api.message(text) if found else "",
            "alternatives": [item.to_dict() for item in found],
            "signed_out": user is None,
        }

    @app.get("/api/suggestions")
    def suggestions(request: Request, session_id: str = "default") -> dict[str, Any]:
        """The chips under the box -- which change with the student's record.

        A fixed row of chips is a row of chips that stops being read on
        the second day.  These are built from what the student actually
        has: the classroom they have open work in, the group that has
        said something, the tools that work on their own record, and a
        pool of university questions that moves round.

        **And they follow the chat.**  The student has asked something and
        PUPA has answered it, so the questions that come next are about
        that answer.  The conversation is read from the service's own
        memory -- the same thread the page is showing -- and given to the
        model with the student's record, so the chips are about where
        the chat has got to.
        """

        from .. import tailor

        user = accounts.current_user(request)
        chips: list[dict[str, str]] = []

        # The conversation the chips must follow.  It is read from the
        # service's own memory, under the same key the chat itself uses,
        # so a student can only ever be shown the chips of their own
        # thread.
        conversation = ""
        if user is not None:
            thread = state["sessions"].get(
                accounts.conversation_key(user, session_id)
            )
            conversation = thread.prompt_block(
                max_turns=3, max_answer_chars=300
            )

        if user is not None:
            try:
                records = accounts.resolver(user).command_records()
            except Exception:  # noqa: BLE001 - the chips are a nicety, not a service
                records = None
            if records is not None:
                # The model writes the chips as well: they are questions
                # for this student and this week, and a fixed row of
                # chips is a row that stops being read.
                written = tailor.the_chips(
                    tailor.the_model(settings),
                    tailor.the_context(records),
                    conversation=conversation,
                )
                if written:
                    chips.extend(written)
                # The classroom with the most open work in it is the one
                # the student is most likely to be thinking about.
                worst = None
                for course in records.courses:
                    name = str(course.get("name", "") or "").strip()
                    if not name:
                        continue
                    open_work = [
                        work
                        for work in (course.get("assignments") or [])
                        if not str(work.get("submission_state", "")).strip()
                    ]
                    if open_work and (worst is None or len(open_work) > worst[1]):
                        worst = (name, len(open_work))
                if worst:
                    chips.append(
                        {
                            "question": f"What is still due in {worst[0]}?",
                            "title": "Still due",
                            "sub": worst[0],
                        }
                    )
                for group in records.groups:
                    name = str(group.get("name", "") or "").strip()
                    if name and not name.endswith("@g.us"):
                        chips.append(
                            {
                                "question": f"What did they say in {name}?",
                                "title": name,
                                "sub": "your WhatsApp group",
                            }
                        )
                        break

        # The tools that work on the student's own record.
        chips.append(
            {
                "question": "What have I missed?",
                "title": "Missed work",
                "sub": "What you have not handed in",
            }
        )
        chips.append(
            {
                "question": "What is my CGPA?",
                "title": "Your CGPA",
                "sub": "Worked out from your marks",
            }
        )
        chips.append(
            {
                "question": "What is on my calendar?",
                "title": "Your calendar",
                "sub": "What is coming up",
            }
        )

        # And a pool of university questions that moves round, so that the
        # row is never the same row twice.
        pool = [
            (
                "What is the credit distribution of the BSc in CSE programme?",
                "Credit distribution",
                "How the CSE degree is structured",
            ),
            (
                "What are the admission requirements for undergraduate programmes?",
                "Admission requirements",
                "What to bring, and what the criteria are",
            ),
            (
                "What is the tuition fee for the BSc in CSE programme?",
                "Tuition fee",
                "What the degree costs",
            ),
            (
                "What is the library fine for a late book?",
                "Library fine",
                "What a late book costs",
            ),
            (
                "When does the semester registration open?",
                "Registration",
                "When the semester opens",
            ),
            (
                "How do I apply for a scholarship?",
                "Scholarships",
                "How to ask for one",
            ),
            (
                "What are the rules for using the computer lab?",
                "Computer lab",
                "The rules of the lab",
            ),
            (
                "What is the grading policy of the university?",
                "Grading policy",
                "How the marks become a grade",
            ),
        ]
        start = 0
        if user is not None:
            try:
                stored = accounts.store.get_record(user, "chip_rotation") or {}
                start = int(stored.get("start", 0) or 0)
            except Exception:  # noqa: BLE001 - the rotation starts at zero
                start = 0
            try:
                accounts.store.set_record(user, "chip_rotation", {"start": start + 1})
            except Exception:  # noqa: BLE001 - a rotation that cannot be kept repeats
                pass
        for index in range(3):
            question, title, subtitle = pool[(start + index) % len(pool)]
            chips.append({"question": question, "title": title, "sub": subtitle})

        return {"chips": chips[:6], "signed_out": user is None}

    # -- the voice -------------------------------------------------------
    # Two voices are on offer and they are not the same promise.  The
    # server's voice is Windows' own speech synthesiser: free, offline,
    # and on this machine.  The browser's voice is the Web Speech API,
    # which Chrome may fetch from the cloud -- so the browser's voice
    # is the fallback, and the server's is the one CAMPUS.PU can
    # promise to keep.
    #
    # Nothing here is required for the assistant to work.  A question
    # typed in the box is a question like any other; the microphone and
    # the speaker are an addition to it.

    @app.get("/api/voice")
    def voice_capability() -> dict[str, Any]:
        """What the interface needs to know about the voice."""

        from .. import voice

        return voice.capability()

    @app.post("/api/voice/speak")
    async def voice_speak(payload: VoiceRequest) -> Response:
        """Speak a piece of text with the machine's own voice."""

        from .. import voice

        text = (payload.text or "").strip()
        if not text:
            raise HTTPException(status_code=400, detail="There is nothing to speak.")
        if not voice.local_voice_available():
            raise HTTPException(
                status_code=503,
                detail="There is no local voice on this machine.",
            )

        # The synthesiser is a subprocess, and a long answer takes a
        # while to say, so it runs off the event loop rather than
        # stopping every other request while it speaks.
        data = await run_in_threadpool(
            voice.synthesise, text, (payload.voice or "").strip()
        )
        if not data:
            raise HTTPException(
                status_code=503, detail="The voice could not be produced."
            )
        return Response(content=data, media_type="audio/wav")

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

    @app.get("/api/live")
    def live() -> dict[str, Any]:
        """Is the assistant reading right now, and what did it last read?

        A student cannot tell a live assistant from a dead one by reading
        its answers: both look finished and both are plausible.  So the
        page asks this instead and says what it hears -- **live**, with the
        clock -- or the truth when it is not.  It costs one dictionary read
        and no I/O, so it can be asked every few seconds without being a
        cost of its own.

        Each source is judged against its own freshness interval.  One
        fresh source does not make every other source current, and this
        status is not a promise of real-time delivery.
        """

        import time as _time

        refresher = getattr(accounts, "refresher", None)
        if refresher is None:
            return {"live": False, "reason": "the refresher has not been built"}
        try:
            snap = refresher.snapshot()
        except Exception as error:  # noqa: BLE001 - a fault is reported, not hidden
            return {"live": False, "reason": str(error)[:200]}

        interval = float(getattr(settings, "connector_refresh_seconds", 10) or 10)
        snapshot_interval = snap.get("interval", interval)
        return _live_status(
            snap, snapshot_interval, fallback_interval=interval
        )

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

    def _the_index_is_being_rebuilt() -> str:
        """What the student is told when the index is mid-rebuild.

        The index is rebuilt in the background after a document is
        taught, and it takes half a minute.  A question asked in those
        seconds is answered from a corpus that does not have the new
        document in it yet, and the student would be told the document
        was not there -- which is true of the index and false of their
        file.
        """

        try:
            from ..knowledge import reindex_status

            state = reindex_status()
        except Exception:  # noqa: BLE001 - the state is a courtesy, not a gate
            return ""
        if not state.get("running"):
            return ""
        return (
            "The index was being rebuilt while this was answered, so a "
            "document you taught a moment ago may not be in the answer yet."
        )

    @app.post("/ask", response_model=AskResponse)
    def ask(payload: AskRequest, request: Request) -> AskResponse:
        assistant = _assistant()
        personal = _personal_context(request, payload.question)
        answer = assistant.ask(payload.question, top_k=payload.top_k, personal=personal)
        body = answer.to_dict()
        citations = body.pop("citations", None)
        body.pop("retrieval", None)
        rebuilding = _the_index_is_being_rebuilt()
        if rebuilding:
            body["warnings"] = list(body.get("warnings") or []) + [rebuilding]
        # The plain surface keeps the pages too, so that the question is
        # answered the same way whether it was asked in the browser or by
        # a script.
        _remember_the_web(accounts.current_user(request), payload.question, body)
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
            error=body.get("error") or "",
            failed=bool(body.get("failed")),
            speech=str(body.get("speech") or ""),
        )

    return app


app = None  # populated lazily by `campus-pu serve`


def get_app() -> FastAPI:
    """Entry point for 'uvicorn campus_pu.api.app:get_app --factory'."""

    return create_app(Settings.from_env())
