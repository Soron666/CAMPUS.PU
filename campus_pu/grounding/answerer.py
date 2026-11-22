"""The grounded answerer: retrieval in, cited answer or refusal out.

This is the module that decides whether the assistant is allowed to speak.
The order of operations matters and is deliberate:

1.  Retrieve evidence.
2.  If the evidence is not sufficient, refuse **without asking the model
    at all**.  A model given thin evidence will still produce a confident
    paragraph; the only reliable way to stop that is not to call it.
3.  Otherwise, ask the model with the evidence in front of it.
4.  Verify every citation the model produced.
5.  If the model said it could not answer, treat the answer as a refusal
    even though the retrieval gate passed -- the model has read the
    passages and found them insufficient.

Step 5 matters: the retrieval gate is a coarse filter, and the model
reading the actual passages is the finer one.
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from typing import Any, Iterator

from ..config import Settings
from ..conversation import Conversation, is_follow_up
from ..corpus.models import SearchHit
from ..llm.prompts import (
    REFUSAL_TEXT,
    SYSTEM_PROMPT,
    build_grounded_prompt,
    build_no_evidence_prompt,
)
from ..llm.provider import LLMProvider, ProviderError, build_provider
from ..retrieval.hybrid import HybridRetriever, SearchResult
from ..textproc import content_tokens, snippet
from .citations import CitationReport, verify_citations

# Phrases that mean the model declined to answer.  Matched case-insensitively
# against the generated answer.
REFUSAL_MARKERS = (
    "i could not find",
    "i could not determine",
    "i cannot find",
    "i can't find",
    "not contain the answer",
    "does not contain the answer",
    "do not have that information",
    "don't have that information",
    "no information about",
    "not mentioned in the sources",
    "not available in the corpus",
    "sources do not answer",
    "does not answer this",
)

#: The confidence reported for an answer that rests on the student's own
#: record.  The corpus confidence is a *retrieval score* -- how well the
#: passages matched the question -- and it has no meaning for a fact read
#: out of the student's own account.  Reading "Attendance: 87%" out of
#: their own SIMS record is not an estimate, so it is reported as 1.0
#: rather than as a number borrowed from the wrong scale.
PERSONAL_CONFIDENCE = 1.0


@dataclass
class Answer:
    """The full result of one question."""

    question: str
    text: str
    refused: bool = False
    refusal_reason: str = ""
    #: Set when the system could not run at all -- the model backend
    #: failed, the corpus is missing.  This is deliberately **not** the
    #: same thing as a refusal: a refusal is the system declining to
    #: answer, an error is the system being unable to try.  Scoring an
    #: error as a refusal would credit the system for a crash.
    error: str = ""
    citations: CitationReport | None = None
    sources: list[dict[str, Any]] = field(default_factory=list)
    #: Titles of every document the retriever considered, in rank order.
    #: Kept separately from ``sources`` because a refusal shows the student
    #: only the top few passages, and the evaluation needs to know what
    #: the retriever actually found.
    retrieved_documents: list[str] = field(default_factory=list)
    #: The text of every retrieved passage, so retrieval recall can be
    #: scored on the evidence rather than on a document title.
    retrieved_texts: list[str] = field(default_factory=list)
    #: Chunk ids of the retrieved passages, so a stored report can be
    #: re-scored against the corpus without re-running the model.
    retrieved_chunk_ids: list[str] = field(default_factory=list)
    confidence: float = 0.0
    provider: str = ""
    model: str = ""
    elapsed_ms: float = 0.0
    retrieval: dict[str, Any] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    #: True when the question was understood as a follow-up to the
    #: previous turn.  It says how the answer was *reached*, not how good
    #: it is.
    follow_up: bool = False
    #: True when the retrieval query had to be widened with the subject
    #: of the previous turn to find enough evidence.
    context_used: bool = False
    #: True when the answer came from the signed-in student's own record
    #: rather than from the university corpus.
    personal: bool = False
    #: Things the student should be told about their connections -- "SIMS
    #: is not connected for this account", for instance.  They are not
    #: warnings about the answer; they are the reason an answer might be
    #: thinner than it should be.
    personal_notes: list[str] = field(default_factory=list)

    @property
    def failed(self) -> bool:
        """True when the system could not produce an answer for any reason."""

        return bool(self.error)

    def to_dict(self) -> dict[str, Any]:
        return {
            "question": self.question,
            "answer": self.text,
            "refused": self.refused,
            "refusal_reason": self.refusal_reason,
            "error": self.error,
            "failed": self.failed,
            "confidence": round(self.confidence, 4),
            "provider": self.provider,
            "model": self.model,
            "elapsed_ms": round(self.elapsed_ms, 2),
            "citations": self.citations.to_dict() if self.citations else None,
            "sources": self.sources,
            "retrieved_documents": self.retrieved_documents,
            "retrieval": self.retrieval,
            "warnings": self.warnings,
            "follow_up": self.follow_up,
            "context_used": self.context_used,
            "personal": self.personal,
            "personal_notes": self.personal_notes,
        }


def _looks_like_refusal(text: str) -> bool:
    lowered = (text or "").lower()
    return any(marker in lowered for marker in REFUSAL_MARKERS)


#: A sentence boundary, used to segment a generated answer without
#: destroying it.  The offsets are kept so a repetition can be cut out
#: of the *original* text rather than out of a re-joined copy of it.
_BOUNDARY = re.compile(r"(?<=[.!?।])\s+|\n+")


def _segments(text: str) -> list[tuple[str, int]]:
    """The sentences of a text, with their offsets in the original.

    The offsets are kept so a repetition can be cut out of the *original*
    text rather than out of a re-joined copy of it.
    """

    segments: list[tuple[str, int]] = []
    start = 0
    for match in _BOUNDARY.finditer(text):
        segment = text[start : match.start()]
        if segment.strip():
            segments.append((segment, start))
        start = match.end()
    if text[start:].strip():
        segments.append((text[start:], start))
    return segments


def _segment_key(segment: str) -> str:
    return " ".join(segment.split()).lower().rstrip(".!?।")


def has_degenerate_repetition(text: str, *, limit: int = 2) -> bool:
    """Whether the text is already repeating itself.

    This is the same rule :func:`cut_repetition` applies, asked as a
    question instead of an instruction.  It exists so that the streaming
    path can **stop the model** the moment it starts to loop, instead of
    generating the loop in full and then cutting it away.

    That matters for speed.  A looping answer runs to the token cap --
    on this machine, 900 tokens at roughly 15 tokens a second is a
    minute of the student's time spent on text that is thrown away.  If
    the repetition is caught while it is being produced, the loop never
    happens.

    The rule is deliberately the same one the cut uses: a sentence that
    has appeared more than ``limit`` times, or a cycle of one to three
    sentences that has gone round twice.  So the early stop fires exactly
    where the cut would have cut -- the answer is the same either way,
    only sooner.
    """

    segments = _segments(text)
    if len(segments) < 3:
        return False

    counts: dict[str, int] = {}
    keys: list[str] = []
    for segment, _ in segments:
        key = _segment_key(segment)
        keys.append(key)
        if not key:
            continue
        counts[key] = counts.get(key, 0) + 1
        if counts[key] > limit:
            return True

    for period in (1, 2, 3):
        if len(keys) < period * 2:
            continue
        first = keys[-period * 2 : -period]
        second = keys[-period:]
        if first == second and any(first):
            return True

    return False


def cut_repetition(text: str, *, limit: int = 2) -> tuple[str, bool]:
    """Cut a degenerate repetition out of a generated answer.

    A small model asked a narrow question will sometimes loop: the same
    two sentences, over and over, until it runs out of tokens.  The
    answer is not *wrong* -- it is unreadable, and every repeat is a
    claim with a citation that then has to be checked, so a loop drags
    the citation accuracy down as well.

    Two patterns are caught:

    * a sentence that appears more than ``limit`` times -- cut just
      before its third appearance, so an answer that legitimately
      mentions the same line twice keeps both mentions;
    * a cycle of one, two or three sentences that has gone round twice
      -- cut before the cycle starts repeating.

    The text is cut, never rewritten.  What the model said up to the
    repetition is kept exactly as it was said.
    """

    if not text:
        return text, False

    segments = _segments(text)

    if len(segments) < 3:
        return text, False

    seen: dict[str, int] = {}
    for segment, offset in segments:
        key = _segment_key(segment)
        if not key:
            continue
        seen[key] = seen.get(key, 0) + 1
        if seen[key] > limit:
            return text[:offset].strip(), True

    # A short cycle that has gone round twice: each sentence appears
    # exactly twice, so the count above never trips.
    for period in (1, 2, 3):
        if len(segments) < period * 2:
            continue
        first = [_segment_key(s) for s, _ in segments[-period * 2 : -period]]
        second = [_segment_key(s) for s, _ in segments[-period:]]
        if first == second and any(first):
            return text[: segments[-period][1]].strip(), True

    return text, False


def _source_payload(hit: SearchHit, label: str) -> dict[str, Any]:
    chunk = hit.chunk
    return {
        "label": label,
        "chunk_id": chunk.chunk_id,
        "document": chunk.title,
        "page": chunk.page,
        "section": chunk.section,
        "locator": chunk.locator,
        "authority": chunk.authority,
        "url": chunk.url,
        "alt_urls": list(chunk.alt_urls),
        "score": round(hit.score, 6),
        "lexical_score": round(hit.lexical_score, 4),
        "dense_score": round(hit.dense_score, 4),
        "snippet": snippet(chunk.text, 280),
    }


@dataclass
class PreparedAnswer:
    """Everything decided before the model is called.

    Splitting the work this way is what lets the plain and the streaming
    paths share one implementation: the retrieval, the gate, the prompt
    and the source set are decided once, and only the generation differs
    between them.
    """

    question: str
    search: SearchResult
    prompt: str = ""
    source_map: dict[str, str] = field(default_factory=dict)
    source_payloads: list[dict[str, Any]] = field(default_factory=list)
    retrieved_documents: list[str] = field(default_factory=list)
    retrieved_texts: list[str] = field(default_factory=list)
    retrieved_chunk_ids: list[str] = field(default_factory=list)
    follow_up: bool = False
    context_used: bool = False
    #: The student's own record, when there is any.
    personal_sources: list[Any] = field(default_factory=list)
    #: True when the student's own record is enough to answer, even
    #: though the university corpus had nothing about the question.  This
    #: is the door through which "how much have I missed?" gets answered
    #: at all: no official document contains one student's attendance.
    personal_sufficient: bool = False
    #: Connection notes -- "SIMS is not connected for this account".
    personal_notes: list[str] = field(default_factory=list)


class GroundedAssistant:
    """The question-answering surface of CAMPUS.PU."""

    def __init__(
        self,
        retriever: HybridRetriever,
        provider: LLMProvider,
        settings: Settings,
    ) -> None:
        self.retriever = retriever
        self.provider = provider
        self.settings = settings

    # -- public ---------------------------------------------------------
    def ask(
        self,
        question: str,
        *,
        top_k: int | None = None,
        history: Conversation | None = None,
        personal: Any = None,
    ) -> Answer:
        """Answer one question.

        With no ``history`` this is exactly the single-turn path the
        benchmark measured.  The conversation only ever enters in two
        places, and both of them are guarded: the prompt carries the
        earlier turns so a reference has something to point at, and the
        retrieval may be widened -- but only when the question on its own
        retrieved nothing usable, and the gate still judges the question
        the student actually asked.

        ``personal`` is the student's own evidence -- their SIMS record,
        their Classroom coursework, their calendar.  When it is present
        it joins the source set as ``P1``, ``P2`` ..., so the answer can
        cite the student's own record and the interface can show where
        the fact came from.
        """

        started = time.perf_counter()

        question = (question or "").strip()
        if not question:
            return Answer(
                question=question,
                text="Please type a question.",
                refused=True,
                refusal_reason="empty question",
            )

        prepared = self._prepare(
            question, top_k=top_k, history=history, personal=personal
        )

        # --- gate 1: is there enough evidence at all? ---
        # The corpus alone, or the student's own record: "how much have I
        # missed?" has no answer in any university document, and refusing
        # it would be wrong.
        if not prepared.search.sufficient and not prepared.personal_sufficient:
            answer = self._refusal(prepared)
            answer.elapsed_ms = (time.perf_counter() - started) * 1000
            return answer

        result = self.provider.generate(
            prepared.prompt,
            system=SYSTEM_PROMPT,
            temperature=self.settings.llm_temperature,
            max_tokens=self.settings.llm_max_tokens,
        )

        answer = self._finish(
            prepared,
            text=result.text,
            ok=result.ok,
            provider=result.provider,
            model=result.model,
            error=result.error,
        )
        answer.elapsed_ms = (time.perf_counter() - started) * 1000
        return answer

    def ask_stream(
        self,
        question: str,
        *,
        top_k: int | None = None,
        history: Conversation | None = None,
        personal: Any = None,
    ) -> Iterator[dict[str, Any]]:
        """Answer a question, yielding the answer while it is produced.

        The events are plain dictionaries so the HTTP layer can forward
        them without knowing anything about the internals:

        ``{"type": "meta", ...}``       once, before any text
        ``{"type": "delta", "text":}``  repeated, as the model writes
        ``{"type": "done", ...}``       once, with the citations
        """

        started = time.perf_counter()

        question = (question or "").strip()
        if not question:
            answer = Answer(
                question=question,
                text="Please type a question.",
                refused=True,
                refusal_reason="empty question",
            )
            yield {"type": "done", "answer": answer.to_dict()}
            return

        prepared = self._prepare(
            question, top_k=top_k, history=history, personal=personal
        )

        # The gate runs before any text is produced, so a refusal arrives
        # as a single event rather than as a stream of tokens.
        if not prepared.search.sufficient and not prepared.personal_sufficient:
            answer = self._refusal(prepared)
            answer.elapsed_ms = (time.perf_counter() - started) * 1000
            yield {"type": "done", "answer": answer.to_dict()}
            return

        yield {
            "type": "meta",
            "question": question,
            "confidence": round(prepared.search.confidence, 4),
            "sources": prepared.source_payloads,
            "follow_up": prepared.follow_up,
            "context_used": prepared.context_used,
            "personal": prepared.personal_sufficient,
            "personal_notes": prepared.personal_notes,
            "refused": False,
        }

        chunks: list[str] = []
        failure = ""
        try:
            for chunk in self.provider.generate_stream(
                prepared.prompt,
                system=SYSTEM_PROMPT,
                temperature=self.settings.llm_temperature,
                max_tokens=self.settings.llm_max_tokens,
            ):
                chunks.append(chunk)
                yield {"type": "delta", "text": chunk}
                # Stop the model the moment it starts to loop.  The
                # generation is the slow part of a question, and a loop
                # is text that is thrown away afterwards anyway.  The
                # answer is cut at the same point the post-hoc cut would
                # have cut it, so the answer is unchanged -- it simply
                # arrives sooner.
                if self.settings.llm_stop_on_repetition:
                    joined = "".join(chunks)
                    if has_degenerate_repetition(joined):
                        break
        except ProviderError as error:
            failure = str(error)

        answer = self._finish(
            prepared,
            text="".join(chunks).strip(),
            ok=not failure,
            provider=self.provider.name,
            model=getattr(self.provider, "model", ""),
            error=failure,
        )
        answer.elapsed_ms = (time.perf_counter() - started) * 1000
        yield {"type": "done", "answer": answer.to_dict()}

    # -- internals ------------------------------------------------------
    def _prepare(
        self,
        question: str,
        *,
        top_k: int | None = None,
        history: Conversation | None = None,
        personal: Any = None,
    ) -> PreparedAnswer:
        """Retrieve, judge, and build the prompt -- without generating."""

        conversation_block = ""
        follow_up = False
        context_used = False

        if history is not None and history.has_history:
            follow_up = is_follow_up(question, has_history=True)
            conversation_block = history.prompt_block()

        search = self.retriever.search(question, top_k=top_k)

        # The rescue.  The question on its own did not retrieve enough
        # evidence.  If it reads as a follow-up, try once more with the
        # subject of the previous turn added to the *retrieval* query.
        # The gate still judges the words the student actually used, and
        # it is held to a slightly higher bar, because a widened search
        # has to work harder to earn the right to answer.
        if not search.sufficient and follow_up and history is not None:
            terms = history.context_terms()
            if terms:
                widened_query = f"{question} {' '.join(terms)}"
                # A question made entirely of function words has no
                # content of its own to judge, so in that case the
                # widened query is what gets judged.
                gate = question if content_tokens(question) else widened_query
                rescue = self.retriever.search(
                    widened_query,
                    top_k=top_k,
                    gate_query=gate,
                    min_coverage=0.6,
                )
                if rescue.sufficient:
                    search = rescue
                    context_used = True

        # --- the student's own record ---
        # A personal question is answered from the student's own record
        # as well as from the corpus, and sometimes *only* from it: no
        # official document contains one student's attendance.  The
        # personal passages are labelled P1, P2 ... so a citation can
        # say "your SIMS record" and mean it.
        personal_sources = list(getattr(personal, "sources", None) or [])
        personal_notes = list(getattr(personal, "notes", None) or [])
        personal_sufficient = bool(personal_sources)

        # --- the source set the model will see ---
        # The personal record comes first: for a personal question it is
        # the most specific evidence there is, and the corpus passages
        # beside it are the general rules.  Corpus passages are only
        # offered when the corpus passed its own gate -- passages the
        # gate rejected are not about the question, and putting them in
        # front of the model would only invite it to quote them.
        hits = search.hits[: self.settings.max_sources_shown] if search.sufficient else []

        labelled: list[tuple[str, str]] = []
        source_map: dict[str, str] = {}
        source_payloads: list[dict[str, Any]] = []

        for source in personal_sources:
            label = str(getattr(source, "label", "") or "")
            text = str(getattr(source, "text", "") or "")
            if not label or not text.strip():
                continue
            labelled.append((label, text))
            source_map[label] = text
            payload = getattr(source, "to_payload", None)
            source_payloads.append(
                payload() if callable(payload) else {"label": label, "document": label}
            )

        for position, hit in enumerate(hits, start=1):
            label = f"S{position}"
            labelled.append((label, hit.chunk.text))
            source_map[label] = hit.chunk.text
            source_payloads.append(_source_payload(hit, label))

        prompt = build_grounded_prompt(question, labelled, conversation_block or None)

        return PreparedAnswer(
            question=question,
            search=search,
            prompt=prompt,
            source_map=source_map,
            source_payloads=source_payloads,
            retrieved_documents=[hit.chunk.title for hit in search.hits],
            retrieved_texts=[
                f"{hit.chunk.title} {hit.chunk.section or ''} {hit.chunk.text}"
                for hit in search.hits
            ],
            retrieved_chunk_ids=[hit.chunk.chunk_id for hit in search.hits],
            follow_up=follow_up,
            context_used=context_used,
            personal_sources=personal_sources,
            personal_sufficient=personal_sufficient,
            personal_notes=personal_notes,
        )

    def _refusal(self, prepared: PreparedAnswer) -> Answer:
        """The gate said no.  The model was never called."""

        return Answer(
            question=prepared.question,
            text=REFUSAL_TEXT,
            refused=True,
            refusal_reason=prepared.search.reason,
            confidence=prepared.search.confidence,
            sources=prepared.source_payloads[:3],
            retrieved_documents=prepared.retrieved_documents,
            retrieved_texts=prepared.retrieved_texts,
            retrieved_chunk_ids=prepared.retrieved_chunk_ids,
            retrieval=prepared.search.to_dict(),
            follow_up=prepared.follow_up,
            context_used=prepared.context_used,
            personal=prepared.personal_sufficient,
            personal_notes=prepared.personal_notes,
        )

    def _finish(
        self,
        prepared: PreparedAnswer,
        *,
        text: str,
        ok: bool,
        provider: str = "",
        model: str = "",
        error: str = "",
    ) -> Answer:
        """Turn generated text into a verified answer, or into a refusal."""

        warnings: list[str] = []
        personal = prepared.personal_sufficient
        notes = prepared.personal_notes
        # The confidence of an answer that rests on the student's own
        # record is not an estimate: the record was read directly from
        # the account the student signed in with.  It is reported as 1.0
        # so that it is not confused with the corpus confidence, which
        # is a retrieval score and can be low for a good answer.
        confidence = (
            PERSONAL_CONFIDENCE if personal and not prepared.search.sufficient
            else prepared.search.confidence
        )

        if not ok:
            # The system could not run.  This is an error, not a
            # refusal, and the two must not be scored the same way.
            warnings.append(f"The model backend failed: {error}")
            return Answer(
                question=prepared.question,
                text="",
                refused=False,
                error=f"model backend failure: {error}",
                refusal_reason="",
                confidence=confidence,
                sources=prepared.source_payloads,
                retrieved_documents=prepared.retrieved_documents,
                retrieved_texts=prepared.retrieved_texts,
                retrieved_chunk_ids=prepared.retrieved_chunk_ids,
                retrieval=prepared.search.to_dict(),
                provider=provider,
                model=model,
                warnings=warnings,
                follow_up=prepared.follow_up,
                context_used=prepared.context_used,
                personal=personal,
                personal_notes=notes,
            )

        text = (text or "").strip()

        # --- gate 2: did the model itself decline? ---
        if not text or _looks_like_refusal(text):
            return Answer(
                question=prepared.question,
                text=REFUSAL_TEXT if not text else text,
                refused=True,
                refusal_reason="the model reported that the sources did not answer the question",
                confidence=confidence,
                sources=prepared.source_payloads,
                retrieved_documents=prepared.retrieved_documents,
                retrieved_texts=prepared.retrieved_texts,
                retrieved_chunk_ids=prepared.retrieved_chunk_ids,
                retrieval=prepared.search.to_dict(),
                provider=provider,
                model=model,
                warnings=warnings,
                follow_up=prepared.follow_up,
                context_used=prepared.context_used,
                personal=personal,
                personal_notes=notes,
            )

        # --- gate 3: did the model loop? ---
        # A small model asked a narrow question sometimes repeats itself
        # until it runs out of tokens.  The answer is cut at the first
        # repetition and the cut is reported, because an answer that
        # repeats itself is not an answer and the student should be
        # able to see that something was removed.
        text, repeated = cut_repetition(text)
        if repeated:
            warnings.append(
                "The model repeated itself; the answer was cut at the first "
                "repetition."
            )

        # --- citation verification ---
        report = verify_citations(text, prepared.source_map)
        if report.invalid_labels:
            warnings.append(
                "The answer cited labels that were not among the sources: "
                + ", ".join(sorted(set(report.invalid_labels)))
            )
        if report.uncited_sentences:
            warnings.append(
                f"{len(report.uncited_sentences)} sentence(s) carried no citation."
            )
        if report.unsupported:
            warnings.append(
                f"{len(report.unsupported)} citation(s) pointed at a passage that "
                "does not strongly support the sentence."
            )

        if self.settings.citation_required and report.total == 0:
            warnings.append(
                "The answer contained no citation at all, so it cannot be traced "
                "to a source document."
            )

        return Answer(
            question=prepared.question,
            text=text,
            refused=False,
            citations=report,
            sources=prepared.source_payloads,
            # The whole retrieval, not just the passages shown to the
            # student.  Retrieval recall is scored on what the retriever
            # returned, and the student only ever sees the top few.
            retrieved_documents=prepared.retrieved_documents,
            retrieved_texts=prepared.retrieved_texts,
            retrieved_chunk_ids=prepared.retrieved_chunk_ids,
            confidence=confidence,
            provider=provider,
            model=model,
            retrieval=prepared.search.to_dict(),
            warnings=warnings,
            follow_up=prepared.follow_up,
            context_used=prepared.context_used,
            personal=personal,
            personal_notes=notes,
        )

    # -- convenience ----------------------------------------------------
    def answer_without_evidence(self, question: str) -> Answer:
        """Ask the model with no sources -- used only for diagnostics."""

        result = self.provider.generate(
            build_no_evidence_prompt(question),
            system=SYSTEM_PROMPT,
            temperature=self.settings.llm_temperature,
            max_tokens=self.settings.llm_max_tokens,
        )
        return Answer(
            question=question,
            text=result.text,
            refused=not result.ok,
            refusal_reason=result.error,
            provider=result.provider,
            model=result.model,
            retrieved_documents=[],
        )


def build_assistant(
    settings: Settings,
    retriever: HybridRetriever,
    provider: LLMProvider | None = None,
) -> GroundedAssistant:
    return GroundedAssistant(
        retriever=retriever,
        provider=provider or build_provider(settings),
        settings=settings,
    )
