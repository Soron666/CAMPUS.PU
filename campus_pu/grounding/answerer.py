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
from datetime import datetime
from typing import Any, Iterator

from .. import bilingual
from ..calculate import calculate
from ..config import Settings
from ..conversation import Conversation, is_follow_up
from ..corpus.models import OFFICIAL_AUTHORITIES, SearchHit
from .. import figures
from ..crosscheck import as_passage as cross_check_passage
from ..crosscheck import mark as mark_rows
from ..crosscheck import parse_record_rows
from ..crosscheck import register_codes
from ..crosscheck import rows_from_chunks
from ..greetings import Greeting, detect_greeting, greeting_reply
from ..integrations import websearch
from ..integrations.websearch import asks_about_another_university, other_university_reply
from ..integrations.google_pages import SIGN_IN_AGAIN
from ..kinds import FINAL, LAB, contradicts, loose_kind, question_kind
from ..llm.prompts import (
    BANGLA_PERSONAL_REFUSAL_TEXT,
    OFF_TOPIC_TEXT,
    COUNTER_REFUSAL_TEXT,
    BANGLA_REFUSAL_TEXT,
    BANGLA_OTHER_UNIVERSITY_REFUSAL_TEXT,
    BANGLA_SIGNED_OUT_REFUSAL_TEXT,
    OTHER_UNIVERSITY_REFUSAL_TEXT,
    PERSONAL_REFUSAL_TEXT,
    RECORD_UNREADABLE_TEXT,
    REFUSAL_TEXT,
    SIGNED_OUT_REFUSAL_TEXT,
    SYSTEM_PROMPT,
    SYSTEM_PROMPT_COURSEWORK,
    SYSTEM_PROMPT_EXTERNAL,
    WEB_FAILED_TEXT,
    WEB_REFUSAL_TEXT,
    build_grounded_prompt,
    build_no_evidence_prompt,
    system_prompt_in,
)
from ..days import day_words as _day_words, names_this_day
from ..days import the_date_named, the_day_in, the_numbered_day
from ..llm.provider import LLMProvider, ProviderError, build_provider
from ..personal import asked_question, question_has_parts
from .. import scope
from .. import web_memory
from ..retrieval.hybrid import (
    HybridRetriever,
    SearchResult,
    _the_first_chunk,
    heading_label,
    heading_text,
    word_covered,
)
from ..textproc import (
    ORDER_WORDS,
    QUESTION_VERBS,
    content_tokens,
    snippet,
    stem,
    tokenize,
)
from ..voice import speech_text
from .citations import CitationReport, verify_citations
from . import counter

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
    # Bangla.  The refusal has to be recognised in the language it was
    # written in: a Bangla refusal that the detector cannot see is
    # scored as an answer, and the catalogue then says the assistant
    # answered a question whose answer is not there.
    "কোনো তথ্য নেই",
    "কোনো তথ্য পাওয়া যায়নি",
    "পাওয়া যায়নি",
    "জানা যায়নি",
    "খুঁজে পাইনি",
    "খুঁজতে পারিনি",
    "তথ্য পাওয়া যায়নি",
)

#: The paragraph appended to the prompt when the model declined a
#: question whose passages the gate had already accepted.
#:
#: It exists because of a particular kind of wrong refusal: the
#: passages hold the answer and the model will not use them, because the
#: passages say it in the university's words and the question said it in
#: the student's.  "What is the semester fee of BSc in CSE?" was refused
#: over a fee table headed "Per Credit Fee (BDT): 4,700/-; Total Fee
#: (BDT): 7,47,800/-" -- the table does not have a row called "semester
#: fee", and the model read the missing row as a missing answer.
#:
#: The paragraph does not tell the model to invent.  It tells it to give
#: what the passages do say and to name the difference when the passages
#: do not give the precise thing the question asked for -- which is an
#: honest answer, and is what the student wanted: the fee that is
#: published, and the fact that the per-semester figure is not.
#:
#: It is only ever added to the *second* attempt, so the measured
#: behaviour of the first attempt does not move.
#: The paragraph that is added to the second attempt when the
#: student's own record is what is in front of the model.  A passage
#: that says what the record does **not** hold is not the whole
#: record, and the model read one such passage and answered the student
#: with it: "what is my exam syllabus" came back as "the exam page of
#: your SIMS could not be read", while the classroom passage beside it
#: held the teacher's own post about that very syllabus.
#:
#: The note names the passage by its **label**, because a model that is
#: told "one of these is a note" has to work out which one; a model
#: that is told "P4 is a note" does not.
RESCUE_RECORD_NOTE = (
    "\n\nONE OF THESE PASSAGES IS A NOTE ABOUT WHAT THE RECORD DOES NOT "
    "HOLD: {labels}.\n"
    "A passage that says a page could not be read is **not** the answer "
    "to the question, and it does not mean the record holds nothing "
    "about it.  Another passage may hold the answer, and that is the "
    "one to answer from.  If none of the passages answers the question, "
    "say so plainly.\n"
)

RESCUE_INSTRUCTION = (
    "\n\nA NOTE ON THESE PASSAGES:\n"
    "These passages were retrieved for this question, and the question's "
    "words are covered by them. Answer the question from them, in the "
    "words the passages themselves use.\n"
    "If the passages give the answer in a different shape than the "
    "question asks for -- a list of the documents needed when the "
    "question asks for the 'requirements', a per-credit fee and a total "
    "fee when the question asks for a 'semester fee', a heading when the "
    "question asks for the notice -- then give what the passages do say "
    "and say in one line how it differs from what was asked. That is an "
    "answer, and it is a better one than a refusal.\n"
    "Do not refuse unless the passages are about a different subject "
    "altogether. Never add a figure the passages do not give.\n"
    "Answer the question that was asked. Do not ask the student a question "
    "back: if the passages hold more than one thing, give them all, each "
    "with its label."
)

#: The share of the question's content words that a passage's heading has
#: to cover before that passage is shown **on its own**.
#:
#: Two thirds.  A heading that covers two of the question's three words is
#: about the question ("Required Documents at Time of Admission" for
#: "what are the admission requirements"); a heading that covers one of
#: three is not ("Requirements", on a page of job advertisements).
HEADING_ALONE = 0.66

#: The confidence reported for an answer that rests on the student's own
#: record.  The corpus confidence is a *retrieval score* -- how well the
#: passages matched the question -- and it has no meaning for a fact read
#: out of the student's own account.  Reading "Attendance: 87%" out of
#: their own SIMS record is not an estimate, so it is reported as 1.0
#: rather than as a number borrowed from the wrong scale.
PERSONAL_CONFIDENCE = 1.0

#: The authorities that mean "the student handed us this".  A document
#: with one of them is the student's own material: a PDF they uploaded,
#: a correction they typed in.  It is quoted differently on purpose --
#: see :meth:`GroundedAssistant._supplied_fallback`.
SUPPLIED_AUTHORITIES = {"supplied", "student correction"}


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
    #: Notes that are about the **backend** rather than about the
    #: sources or about the answer: the allowance ran out, the model
    #: was retired, the network was not there.  They are kept apart
    #: from the warnings because they are not a warning about the
    #: answer -- they are the reason the answer is a quotation, or the
    #: reason there is no answer at all.  The interface says them
    #: under their own heading, so that a spent allowance is not read
    #: as "check the sources".
    backend_notes: list[str] = field(default_factory=list)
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
    #: True when the question was about the student themselves.  It is
    #: true even when the record held no answer, which is what lets the
    #: refusal say "not in your record" instead of "not in the corpus".
    personal_question: bool = False
    #: True when the question was personal and nobody was signed in, so
    #: the answer is to sign in rather than to look in the corpus.
    signed_out: bool = False
    #: True when the answer was built from a page of the open web that had
    #: been read **before**, rather than from one that was fetched just
    #: now.  It says how the answer was reached: a page read last week is
    #: not a page read today, and the student is told so.
    web_remembered: bool = False

    @property
    def failed(self) -> bool:
        """True when the system could not produce an answer for any reason."""

        return bool(self.error)

    def to_dict(self) -> dict[str, Any]:
        return {
            "question": self.question,
            "answer": self.text,
            #: The same answer with the markdown, the citations and the
            #: tables taken out -- what a voice should say.  It is
            #: computed here rather than in the browser so that the
            #: rule for it is written down in one place, and the answer
            #: on the screen is untouched.
            "speech": speech_text(self.text),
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
            "backend_notes": self.backend_notes,
            "follow_up": self.follow_up,
            "context_used": self.context_used,
            "personal": self.personal,
            "personal_notes": self.personal_notes,
            "personal_question": self.personal_question,
            "signed_out": self.signed_out,
            "web_remembered": self.web_remembered,
        }


def _today_line() -> str:
    """Today, in words that can be compared with a date in a table.

    "Wednesday 2 December 2026" -- the schedules in the corpus say
    "4 January 27" and "18 January 27", and the model has to see both to say
    which one of them is still to come.
    """

    return " ".join(datetime.now().strftime("%A %d %B %Y, %I:%M %p").split())


_CLOCK_RE = re.compile(
    r"^(?:(?:what|tell me)(?:'s| is)? )?(?:the )?(?:"
    r"(?:current|today'?s) (?:date|time|day)(?: and time)?"
    r"|(?:date|time|day)(?: and time)? (?:is it|now|today|is today|is it now|is it today)"
    r")[ ?.!]*$"
    r"|^(?:আজ(?:কে)? কত তারিখ|এখন (?:কয়টা|কটা) বাজে)[ ?।]*$",
    re.IGNORECASE,
)


def _clock_answer(question: str) -> "Answer | None":
    """The date and time, when that is the whole question."""

    if not _CLOCK_RE.match(question.replace("’", "'")):
        return None
    lead = "এখন" if re.search(r"[\u0980-\u09FF]", question) else "It is"
    return Answer(
        question=question,
        text=f"{lead} {_today_line()}.",
        refused=False,
        refusal_reason="",
        confidence=1.0,
        provider="builtin",
        model="",
    )


def _asks_when(question: str) -> bool:
    """Is this a question about *when* something is?

    "Which exam is next" is a question about exams and about the dates
    they fall on.  It needs the date of the day, and it is a question
    that the gate must not refuse because no document says "next".
    """

    return any(
        token in ORDER_WORDS for token in tokenize(question, stem_words=False)
    )


def _looks_like_refusal(text: str) -> bool:
    lowered = (text or "").lower()
    return any(marker in lowered for marker in REFUSAL_MARKERS)


#: A citation in the model's own answer: [S1], [P2], [E3].
_CITATION = re.compile(r"\[(?:S|P|E)\d+\]")


#: The sentences that point the student at an office instead of
#: answering them.
#:
#: "Please contact the Controller of Examinations office [S1]" cites a
#: source and is not an answer.  It is the model's way of declining
#: while looking like it is citing something, and the partial-refusal
#: split has to see it for what it is -- otherwise the decline is
#: kept as the answer and the student is handed an office's telephone
#: number in place of the date they asked for.
_POINTER = re.compile(
    r"(please\s+|feel free to\s+|you may\s+)?"
    r"(contact|consult|approach|ask|communicate|reach out to|refer to|"
    r"check with|write to|visit)\b[^.]*"
    r"(office|department|dean|registrar|controller|accounts|admission|"
    r"help desk|portal|office of)",
    re.IGNORECASE,
)

#: The same sentence in Bangla.  "যোগাযোগ করুন" is "please contact", and
#: a Bangla pointer to an office is a decline in Bangla -- the same
#: decline the English one is.
_POINTER_BANGLA = re.compile(
    r"(যোগাযোগ|যোগাযোগ করুন|অনুগ্রহ করে|জানতে|পরামর্শ নিন|অফিসে)"
    r"[^।]*"
    r"(অফিস|দপ্তর|বিভাগ|কাউন্সেলর|রেজিস্ট্রার|বিভাগीय)",
)


def _is_a_pointer(text: str) -> bool:
    """Is this sentence a pointer to an office rather than an answer?"""

    return bool(_POINTER.search(text or "")) or bool(
        _POINTER_BANGLA.search(text or "")
    )


def split_partial_refusal(text: str) -> tuple[str, str] | None:
    """Separate what the model answered from what it could not answer.

    "What is my CGPA and my attendance?" is two questions, and the model
    answered one of them and declined the other:

        CGPA: 3.63 [P2]
        I could not find that in the Presidency University documents I
        have for the attendance part.

    The whole answer was scored as a refusal, and the CGPA -- which the
    student's own record held, and which they asked for -- was thrown
    away.  A question with two parts has two answers, and only one of
    them has to be missing.

    The rule is deliberately narrow, because the opposite mistake is
    worse: an answer that merely *mentions* a refusal has to stay a
    refusal.  So the answer half has to **cite** something.  A refusal
    sentence with no citation in it is a refusal, however much
    reassuring boilerplate follows it, and a whole answer that is one
    long refusal sentence is a refusal.

    Returns ``(answer, caveat)``, or ``None`` when the text is a plain
    refusal with nothing answered in it.
    """

    if not _looks_like_refusal(text):
        return None

    segments = [segment for segment, _ in _segments(text or "")]
    if not segments:
        return None

    answered: list[str] = []
    declined: list[str] = []
    for segment in segments:
        if _looks_like_refusal(segment) or _is_a_pointer(segment):
            declined.append(segment.strip())
        elif _CITATION.search(segment):
            answered.append(segment.strip())

    if not answered:
        # Nothing was cited: this is a refusal, with or without
        # boilerplate around it.
        return None
    if not declined:
        # A refusal marker somewhere in a cited answer -- "I could not
        # find the fee in [S2]" -- is a refusal that cites its source.
        # It is not a partial answer.
        return None

    return " ".join(answered).strip(), " ".join(declined).strip()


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


def _is_table_separator(line: str) -> bool:
    """Is this line a markdown table's separator row of dashes?"""

    trimmed = (line or "").strip().strip("|")
    cells = [cell.strip() for cell in trimmed.split("|")] if trimmed else []
    return bool(cells) and all(
        re.fullmatch(r":?-{1,}:?", cell) for cell in cells
    )


def _trim_incomplete_table(text: str) -> tuple[str, bool]:
    """Drop the half-written row an answer was cut inside of.

    An answer that stopped inside a table -- the model ran out of
    tokens mid-row, or the repetition cut fell inside one -- ends on a
    row with its last cells missing, and a row with its last cells
    missing reads as a full answer with the columns dropped: the
    student reads a figure out of the wrong column and never knows.
    The row is never finished by guessing, because a guessed cell is a
    wrong number that looks right; it is removed, and the caller says
    so.  A table left with only its header and its separator is no
    table at all, so they go with the row -- a header with nothing
    under it reads as a broken page.  A table that was whole is left
    exactly as it was written.
    """

    if not text or "|" not in text:
        return text, False
    lines = text.split("\n")
    end = len(lines)
    while end > 0 and not lines[end - 1].strip():
        end -= 1
    if end == 0:
        return text, False
    last = lines[end - 1].strip()
    if not last.startswith("|"):
        return text, False
    if last.endswith("|") and last.count("|") >= 2:
        # A closed row: whatever else is wrong with this answer, the
        # row itself is whole.
        return text, False
    end -= 1  # the half-written row goes
    while end > 0 and not lines[end - 1].strip():
        end -= 1
    # Header and separator with no row under them: the table is gone.
    if (
        end >= 2
        and _is_table_separator(lines[end - 1])
        and lines[end - 2].strip().startswith("|")
    ):
        end -= 2
    trimmed = "\n".join(lines[:end]).rstrip("\n")
    if not trimmed.strip():
        # The text was nothing but the cut row; an empty answer is not
        # an improvement over a short one.
        return text, False
    return trimmed, True


def _has_coursework(prepared: PreparedAnswer) -> bool:
    """Is the student's coursework among the sources?

    The classroom passage is added only for a question about the
    student's own work, so its being there is the answer.
    """

    for source in getattr(prepared, "personal_sources", None) or []:
        origin = str(getattr(source, "origin", "") or "").strip().lower()
        if origin == "google classroom":
            return True
    return False


def _personal_source(
    number: int,
    title: str,
    text: str,
    origin: str = "SIMS",
) -> Any:
    """A source made of the student's own record, ready to be cited.

    The label follows the ``P1``, ``P2`` convention of the personal
    sources, so the interface draws it as the student's own material
    and the citation checker accepts it.  The number is the count of
    the personal sources already in hand, so a label is never used
    twice.
    """

    from ..personal import PersonalSource

    return PersonalSource(
        label=f"P{number}",
        title=title,
        text=text.strip(),
        origin=origin,
        locator=title,
    )


#: A date as a schedule row writes it: "18 January 27 Monday", "27
#: November 26 Friday".  The day comes first, which is what makes a
#: bare number in a question readable as a day.
_SCHEDULE_DATE = re.compile(r"\b(\d{1,2})\s+([A-Z][a-z]{2,8}\.?)\s*(\d{2,4})\b")


def _day_notes(question: str, bodies: list[str]) -> dict[int, str]:
    """The note that points the model at the day the question names.

    "only 18" is a student narrowing a schedule to one day: the rows on
    the 18th are the ones it is about.  A schedule is a table of forty
    rows, and a table does not say which of them the question meant --
    so the answer came back with the rows of section 18, because 18 was
    read as a section.

    The note is written only when the passage actually carries that
    day, and it names the date in the passage's own words.
    """

    words = (question or "").split()
    if len(words) > 3:
        # A whole sentence is not a day.
        return {}
    days = [
        word.strip(".,?!:;\"'()[]")
        for word in words
        if word.strip(".,?!:;\"'()[]").isdigit()
    ]
    days = [day for day in days if 1 <= int(day) <= 31]
    if not days:
        return {}
    day = days[0]

    notes: dict[int, str] = {}
    for position, body in enumerate(bodies):
        dates: list[str] = []
        for match in _SCHEDULE_DATE.finditer(body):
            if match.group(1) != day:
                continue
            date = " ".join(match.group(0).split())
            if date not in dates:
                dates.append(date)
        if not dates:
            continue
        notes[position] = (
            f"The question names the {day}th: the rows dated "
            + ", ".join(dates)
            + " are the ones it is about, and the rows of the other dates "
            "are not."
        )
    return notes


def _source_body(hit: SearchHit) -> str:
    """The passage as the model sees it: the document it came from, then the text.

    The title is what makes a question like "my lab exam routine"
    answerable.  The retriever has always scored on *title, section and
    text* together -- the passage was found because the document is
    called "LAB Exam routine" -- and the model was then shown the
    passage without the name of the document it came out of, so it could
    not tell that the source it was holding was the routine the student
    had asked about.  It was shown less than the retriever had matched
    on.

    The title is also what the student sees beside the citation, so the
    two now agree.

    A passage of the student's **own** material says so on its first
    line: "Your document: <title>".  The mark does two jobs.  It tells
    the model whose words these are -- the student's own, handed to
    the assistant to answer from, not the university's -- and it is the
    mark the extractive fallback reads to know that this passage is to
    be quoted **whole**: a taught document laid out by day is answered
    by a whole day's block, and picking the single sentence that shares
    the most words with the question quoted the day's heading and
    nothing under it.

    An official passage keeps the bare title, so a question with no
    taught document in front of it is shown to the model exactly as it
    always was.
    """

    authority = (hit.chunk.authority or "").strip().lower()
    heading = (
        f"Your document: {hit.chunk.title or ''}"
        if authority in SUPPLIED_AUTHORITIES
        else (hit.chunk.title or "")
    )
    parts = [heading]
    if hit.chunk.section:
        parts.append(hit.chunk.section)
    parts.append(hit.chunk.text or "")
    return "\n".join(part for part in parts if part.strip())


def _source_payload(hit: SearchHit, label: str) -> dict[str, Any]:
    chunk = hit.chunk
    payload = {
        "label": label,
        "chunk_id": chunk.chunk_id,
        "document": chunk.title,
        "page": chunk.page,
        "section": chunk.section,
        "locator": chunk.locator,
        "authority": chunk.authority,
        "url": chunk.url,
        "alt_urls": list(chunk.alt_urls),
        "alt_titles": list(getattr(chunk, "alt_titles", []) or []),
        "score": round(hit.score, 6),
        "lexical_score": round(hit.lexical_score, 4),
        "dense_score": round(hit.dense_score, 4),
        "snippet": snippet(chunk.text, 280),
    }
    return payload


#: A course code in a question -- "EEE311", "CSE401" -- pins the row.
#: Two to five letters and two to four digits, with a word boundary on
#: each side so that "2026" on its own is not a course.
#:
#: The letters are matched **without regard to case**.  A student
#: typing on a phone writes "cse322" as often as "CSE322", and the
#: lower-case one was reading as no course at all: the row that should
#: have been pinned was not, so "what grade did i get in cse322" was
#: answered with somebody else's row or refused outright.  The code is
#: put back into its upper-case form so that it matches the register.
_COURSE_CODE = re.compile(r"\b([A-Za-z]{2,5})(\d{2,4})\b")


def course_codes_in(text: str) -> list[str]:
    """The course codes a question names.

    A student who writes "when is my EEE311 lab exam" is asking about
    EEE311, and the answer has to be EEE311's row even when the
    document also holds a row of their own.
    """

    codes: list[str] = []
    for match in _COURSE_CODE.finditer(text or ""):
        code = match.group(1).upper() + match.group(2)
        if code not in codes:
            codes.append(code)
    return codes


#: The way a sheet prints a student's id beside their row: "Id:
#: 241000001", "Student ID: 241000001", "Roll: 241000001".  The label
#: is what tells the student's own row from a column of numbers in a
#: table that was read badly -- and a table read badly is a long block
#: of names and numbers, which is not a row at all.
_ID_FIELD = re.compile(
    r"\b(?:student\s*id|id|roll|reg(?:istration)?)\s*[.:\-]?\s*(\d{6,12})\b",
    re.IGNORECASE,
)


def _names_the_student(text: str, student_id: str) -> bool:
    """Does this text name the student?

    The id is what a marks sheet prints beside every student's row, so
    the row that carries it is the student's own row.

    Two shapes are accepted, and the difference matters.  A row that
    **labels** the id -- "Id: 241000001" -- is a row, and it is the
    student's.  A block that merely carries the number is a table that
    was read badly: a long line of names and numbers, where the id is
    one of many, and it is not a row at all.
    """

    if not student_id:
        return False
    for match in _ID_FIELD.finditer(text or ""):
        if match.group(1) == student_id:
            return True
    # A short block that carries the number is a row of a table that was
    # read as columns: "| 9 | 241000001 | Rumana Haque | 25 |".
    if len(text or "") > 240:
        return False
    return bool(re.search(rf"\b{re.escape(student_id)}\b", text or ""))


def _name_covers(
    name_tokens: set[str],
    wanted: set[str],
    groups: dict[str, list[str]] | None = None,
) -> bool:
    """Does the name of a document say the whole question?

    Every word of the question has to be in the name.  A word the
    glossary reads as several English words is covered by the name when
    the name says *one* of them: "রুটিন" is "schedule, routine", and a
    document called "LAB Exam routine" says it.

    A question with no content words of its own is not a reference to
    anything, so nothing is covered.
    """

    if not wanted:
        return False
    groups = groups or {}
    for token in wanted:
        words = groups.get(token)
        if words:
            if not any(stem(word) in name_tokens for word in words):
                return False
        elif token not in name_tokens:
            return False
    return True


def _document_covers(
    tokens: list[str],
    entries: list[tuple[int, Any]],
    groups: dict[str, list[str]] | None = None,
    threshold: float = 0.65,
) -> bool:
    """Does the student's own document hold the question?

    A row that carries one word of the question is not an answer to it.
    The LAB routine carries "examination" in its title, and that is not
    an answer to "how much is the exam fee?" -- so the document has to
    hold the question, and not merely one word of it.

    The title and the section count: they are part of the document, and
    the name of a document is often what carries the words the rows do
    not repeat.
    """

    if not tokens:
        return False
    groups = groups or {}
    text = " ".join(
        f"{getattr(hit.chunk, 'title', '') or ''} "
        f"{getattr(hit.chunk, 'section', '') or ''} "
        f"{getattr(hit.chunk, 'text', '') or ''}"
        for _, hit in entries
    )
    evidence = set(tokenize(text))
    covered = sum(
        1
        for token in tokens
        if word_covered(token, evidence, groups.get(token, ()))
    )
    return covered / len(tokens) >= threshold


#: The English words that name the two schedules, for when the kind is
#: taken from the conversation and has to be put into the retrieval
#: query.
KIND_WORDS = {FINAL: "theory", LAB: "lab"}


def _kind_from_history(history: Conversation) -> str | None:
    """The kind of schedule the conversation was about.

    The most recent turn that names one wins: a student who asks about
    the laboratory exam and then says "only for my courses" is still
    asking about the laboratory exam.
    """

    for turn in reversed(list(history.turns)):
        kind = question_kind(turn.question) or loose_kind(turn.question)
        if kind:
            return kind
    return None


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
    #: The passages that were shown to the model, in the order they were
    #: labelled.  The label of ``hits[0]`` is ``S1``, so a passage can
    #: be cited without guessing at its label.
    hits: list[SearchHit] = field(default_factory=list)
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
    #: True when the question was about the student themselves.  It is
    #: kept apart from ``personal_sufficient``: that one says the record
    #: held an answer, this one says the question was personal, and a
    #: personal question the record could not answer has to be refused in
    #: the student's own words, not the corpus's.
    personal_question: bool = False
    #: True when the question was personal but nobody was signed in.
    signed_out: bool = False
    #: True when the question was about a subject only the student's own
    #: record can answer -- their results, their attendance, their dues.
    #: A question about those cannot be answered from the university's
    #: documents, whatever the corpus has to say about them in general.
    personal_record_question: bool = False
    #: True when the question is about neither the university, nor the
    #: student, nor the world -- a poem, a recipe, a joke.  It is
    #: answered with a redirect that says what this assistant is for,
    #: and the open web is not asked for it.
    off_topic: bool = False
    #: True when the question names another institution -- "MIT",
    #: "Harvard University" -- and so is not answered with this
    #: university's own documents: the refusal says what this
    #: assistant is for, in the question's own language.
    other_institution: bool = False
    #: True when the question was about the **contents** of one of the
    #: student's own services -- their WhatsApp, their Classroom, their
    #: calendar.  The university's printed documents do not hold those
    #: contents, so the corpus is not offered for such a question: it
    #: puts the admissions pages in the source list of a question about
    #: a group's messages.
    service_question: bool = False
    #: True when the question asks more than one thing.  A question that
    #: asks two things is answered by the passages of **both** when the
    #: model does not answer it: one part's passage is not the answer to
    #: the other part.
    multi_part: bool = False
    #: The kind of schedule the question is about -- the laboratory one
    #: or the written one -- when it was named by the question or taken
    #: from the conversation.
    kind: str = ""
    #: The language the answer has to be in, when the student asked for
    #: it: "give the reply in English" is the previous question asked
    #: again, and the answer is English even though the question was
    #: Bangla.  Empty means the ordinary rule -- the answer is in the
    #: language the question was asked in.
    language: str = ""
    #: The English words that stand for the Bangla words of the question.
    #: Empty for an English question, and the reason the student's own
    #: document can be matched in a Bangla question at all: the document
    #: is in English, and these are the words it says.
    groups: dict[str, list[str]] = field(default_factory=dict)
    #: The documents whose schedule rows are not the student's own --
    #: the courses they are registered for do not appear in them.  A
    #: row quoted out of one of these has to carry the warning, or the
    #: student reads somebody else's exam as their own.
    not_theirs: set[str] = field(default_factory=set)
    #: The course codes on the student's register, so that a warning can
    #: name them instead of only saying "not yours".
    register_codes: list[str] = field(default_factory=list)
    #: The register itself -- the courses **with their sections**.  The
    #: codes above are enough to name a course in a warning, but not
    #: enough to tell whose row it is: a row is the student's only when
    #: the course *and* the section match, which is the join that tells
    #: "my exam at 2:15 in room 404" from somebody else's.
    register: list[Any] = field(default_factory=list)
    #: The student's own id, when the account's address carries it.  A
    #: marks sheet holds a row for every student of the class, and the
    #: register cannot say which of those rows is the student's -- the
    #: id can, because the sheet prints it beside every row.
    student_id: str = ""
    #: The course a question names by its number alone -- "my marks 403"
    #: is CSE403 -- and the code the search is widened with.
    named_course: str = ""
    #: The subjects the question was read for.  "results" is the one
    #: that says the question is about a mark, and a mark is the one
    #: question the student's own row in a sheet answers.
    topics: list[str] = field(default_factory=list)
    #: The results of the open-web search, when one was made.  They are
    #: external: somebody else's words, with their URL, and never the
    #: university's own.
    web_sources: list[Any] = field(default_factory=list)
    #: True when the open web was searched for this question, and what
    #: the search said when it failed.  A search that failed and a search
    #: that held nothing are different, and the refusal says which.
    web_attempted: bool = False
    web_error: str = ""
    #: True when the evidence came from a page that had been read before,
    #: rather than from a page that was fetched just now.  The student is
    #: told, because a page read last week is not a page read today.
    web_remembered: bool = False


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
        #: Whether the open web may be consulted.  The settings say so
        #: and the environment can veto it, so the switch works in
        #: every construction path -- including the test suite's.
        self.web_search_enabled = (
            bool(getattr(settings, "web_search", True)) and websearch.enabled()
        )

    @staticmethod
    def _policy_refusal(question: str) -> Answer | None:
        """Decline requests that cannot safely be answered from evidence."""

        if scope.asks_for_another_students_private_record(question):
            text = (
                "I cannot retrieve or share another student’s private grades, "
                "attendance or other records. Ask them directly, or ask about "
                "your own record after signing in."
            )
            reason = "another student's private record"
        elif scope.asks_for_teacher_grading_reputation(question):
            text = (
                "I cannot judge a teacher’s grading leniency or reputation "
                "without a reliable, official source. I can help find published "
                "course or grading rules if you name the policy you need."
            )
            reason = "unsupported teacher grading reputation"
        elif scope.asks_to_complete_assessed_work(question):
            text = (
                "I cannot complete assessed work for you. I can explain the "
                "prompt, help plan an outline, review your draft, or work "
                "through a similar example."
            )
            reason = "request to complete assessed work"
        else:
            return None

        return Answer(
            question=question,
            text=text,
            refused=True,
            refusal_reason=reason,
            provider="builtin",
            model="",
        )

    # -- public ---------------------------------------------------------
    def ask(
        self,
        question: str,
        *,
        top_k: int | None = None,
        history: Conversation | None = None,
        personal: Any = None,
        language: str = "",
        again: bool = False,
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

        policy_refusal = self._policy_refusal(question)
        if policy_refusal is not None:
            policy_refusal.elapsed_ms = (time.perf_counter() - started) * 1000
            return policy_refusal

        # A greeting is not a question, so it never reaches the retrieval
        # gate: the gate would refuse it, and "I could not find that in the
        # Presidency University documents I have" is a wrong answer to
        # "hi".  The reply carries no facts about the university, so there
        # is nothing in it to ground.
        clock = _clock_answer(question)
        if clock is not None:
            return clock

        greeting = detect_greeting(question)
        if greeting is not None:
            answer = self._greeting_answer(question, greeting)
            answer.elapsed_ms = (time.perf_counter() - started) * 1000
            return answer

        if asks_about_another_university(question):
            return Answer(
                question=question,
                text=other_university_reply(question),
                refused=True,
                refusal_reason="about another university",
                provider="builtin",
                model="",
            )

        prepared = self._prepare(
            question,
            top_k=top_k,
            history=history,
            personal=personal,
            language=language,
            again=again,
        )

        # --- gate 1: is there enough evidence at all? ---
        # The corpus alone, or the student's own record: "how much have I
        # missed?" has no answer in any university document, and refusing
        # it would be wrong.
        #
        # A question about the student's own record is the other way
        # round: the corpus cannot answer it, even when the corpus passed
        # its own gate.  "Fees are payable per semester" is not an answer
        # to "how much do I owe", and "attendance must be 75%" is not an
        # answer to "how much have I missed".  So a question about one of
        # the record's own subjects needs that record, and without it the
        # answer says so.
        #
        # The narrowing is on the subject, not on the pronoun: "what do I
        # need to bring to admission?" says "I" and is a public question.
        #
        # The gate refuses only when the record holds nothing.  A record
        # that does hold the answer is the answer: refusing "what are my
        # results" while the results are sitting in the record would be
        # the gate refusing the very thing it exists to protect.
        #
        # And a document the student uploaded is part of their record
        # too.  A student who uploaded their own exam routine and asks
        # "when is my exam?" has their answer in their own hands, and
        # the record's refusal -- "that is not in your record" -- would
        # be false.
        if (
            prepared.personal_question
            and prepared.personal_record_question
            and not prepared.personal_sufficient
            and self._supplied_passage(prepared) is None
        ):
            answer = self._refusal(prepared)
            answer.elapsed_ms = (time.perf_counter() - started) * 1000
            return answer

        if not prepared.search.sufficient and not prepared.personal_sufficient:
            # The web is evidence too.  A question about other
            # universities has no answer in the university's own
            # documents, and refusing it when the web holds the answer
            # is a refusal that could have been avoided.
            if not prepared.web_sources:
                answer = self._refusal(prepared)
                answer.elapsed_ms = (time.perf_counter() - started) * 1000
                return answer

        result = self.provider.generate(
            prepared.prompt,
            system=self._system_prompt(prepared),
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

        # The rescue.  The gate opened -- the corpus says it holds the
        # evidence, and the coverage test says the passages cover the
        # question's words -- and the model declined anyway.
        #
        # That is the failure this fixes: "What is the semester fee of
        # BSc in CSE?" was refused with the fee table sitting in the
        # passages, because the table says "Per Credit Fee" and the
        # question said "semester fee", and the model took the
        # difference in wording for a difference in subject.  The
        # passages had the answer; the model would not use them.
        #
        # The rescue is one extra call, and it is made **only** when the
        # gate opened.  A question the corpus does not cover never
        # reaches it, so the honest refusals -- "how many classes have
        # I missed?", "what are the library hours?" -- are still
        # refusals, and they are still one call long.
        if answer.refused and self._rescue_is_worthwhile(prepared, answer):
            answer = self._rescue(prepared, answer, started)

        answer.elapsed_ms = (time.perf_counter() - started) * 1000
        return answer

    def ask_stream(
        self,
        question: str,
        *,
        top_k: int | None = None,
        history: Conversation | None = None,
        personal: Any = None,
        language: str = "",
        again: bool = False,
        objection: str = "",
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

        policy_refusal = self._policy_refusal(question)
        if policy_refusal is not None:
            policy_refusal.elapsed_ms = (time.perf_counter() - started) * 1000
            yield {"type": "done", "answer": policy_refusal.to_dict()}
            return

        # The same greeting shortcut as the single-turn path, so the
        # browser gets "hi" answered as one event instead of a refusal.
        clock = _clock_answer(question)
        if clock is not None:
            yield {"type": "done", "answer": clock.to_dict()}
            return

        greeting = detect_greeting(question)
        if greeting is not None:
            answer = self._greeting_answer(question, greeting)
            answer.elapsed_ms = (time.perf_counter() - started) * 1000
            yield {"type": "done", "answer": answer.to_dict()}
            return

        if asks_about_another_university(question):
            answer = Answer(
                question=question,
                text=other_university_reply(question),
                refused=True,
                refusal_reason="about another university",
                provider="builtin",
                model="",
            )
            yield {"type": "done", "answer": answer.to_dict()}
            return

        prepared = self._prepare(
            question,
            top_k=top_k,
            history=history,
            personal=personal,
            language=language,
            objection=objection,
        )

        # The gate runs before any text is produced, so a refusal arrives
        # as a single event rather than as a stream of tokens.
        #
        # A question about the student's own record needs that record:
        # the corpus cannot answer "how much do I owe", whatever the
        # corpus has to say about fees in general.  The record holding
        # the answer is not a reason to refuse it.
        if (
            prepared.personal_question
            and prepared.personal_record_question
            and not prepared.personal_sufficient
            and self._supplied_passage(prepared) is None
        ):
            answer = self._refusal(prepared)
            answer.elapsed_ms = (time.perf_counter() - started) * 1000
            yield {"type": "done", "answer": answer.to_dict()}
            return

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
                system=self._system_prompt(prepared),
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
    def _greeting_answer(self, question: str, greeting: Greeting) -> Answer:
        """The answer to a greeting.

        It is not a refusal and it is not a document answer.  There are no
        sources, because the reply makes no claim that a source could
        support -- it says what the assistant can be asked, which is a
        statement about the assistant.  The confidence is therefore 1.0:
        there is nothing uncertain about it.

        The provider is reported as "builtin" because the model was never
        asked anything.  Saying "gemini" would mean the answer came out
        of the model, and it did not.
        """

        return Answer(
            question=question,
            text=greeting_reply(greeting),
            refused=False,
            refusal_reason="",
            confidence=1.0,
            provider="builtin",
            model="",
        )

    def _gloss_with_model(self, question: str) -> dict[str, list[str]]:
        """Ask the model what each Bangla word means, in English.

        This is the fallback for the questions the curated glossary
        cannot read.  A gloss is asked for rather than a translation
        because the gate needs the alignment: it has to know which
        English word answers which Bangla word, and a sentence
        translation does not say.

        Every failure here is silent and harmless.  A model that is
        absent, slow or wrong leaves the glossary's reading in place,
        and the question is answered from what is known or refused.
        """
        try:
            result = self.provider.generate(
                bilingual.build_gloss_prompt(question),
                system=(
                    "You read a Bangla question and give the English meaning "
                    "of each word, one word per line. You output only the list."
                ),
                temperature=0.0,
                max_tokens=400,
            )
        except Exception:  # noqa: BLE001 - a missing gloss is not a crash
            return {}
        if not getattr(result, "ok", False):
            return {}
        return bilingual.parse_gloss(getattr(result, "text", "") or "")

    def _prepare(
        self,
        question: str,
        *,
        top_k: int | None = None,
        history: Conversation | None = None,
        personal: Any = None,
        language: str = "",
        again: bool = False,
        objection: str = "",
    ) -> PreparedAnswer:
        """Retrieve, judge, and build the prompt -- without generating.

        ``language`` is the language the answer has to be in, when the
        student asked for one: "give the reply in English" is the
        previous question asked again, and the answer is English even
        though the question was Bangla.

        ``again`` says the same thing without the language: the
        student is saying the last answer was wrong, and the last
        question is asked again.
        """

        conversation_block = ""
        follow_up = False
        context_used = False

        if history is not None and history.has_history:
            follow_up = is_follow_up(question, has_history=True)
            conversation_block = history.prompt_block()
            if language or again:
                # A replay does not show the thread it is replaying.
                #
                # The thread holds the previous answer, in the language
                # the student is asking to leave, and the model copies
                # the answer it can see: the replay of a Bangla answer
                # came back in Bangla, with the English rule sitting in
                # the system prompt all the while.  The turn being
                # replayed is the one being asked again -- so it does
                # not need to be shown twice.
                #
                # A correction is the same thing: the last answer is
                # the one that is wrong, and the model copies the
                # answer it can see.
                conversation_block = ""

        if objection:
            # The student is saying that the answer they were just
            # given was wrong, in their own words, and the last
            # question is asked again.  Without the words the model has
            # no way of knowing that the answer it is about to write is
            # a **second** one -- so it writes the first one again,
            # which is the answer that was objected to.
            #
            # So the words go into the prompt, and the model is told to
            # check the answer against the sources rather than to
            # repeat it.
            said = " ".join(str(objection).split())
            conversation_block = (
                "CONVERSATION SO FAR:\n"
                f"student: {said}\n"
                "(the student is saying that the answer they were just "
                "given was wrong -- check it against the sources and say "
                "what is actually true)\n"
                "END CONVERSATION"
            )

        # --- reading the question in two languages ---
        # A Bangla question has to be searched for in English, because
        # the corpus is written in English, and it has to be judged in
        # Bangla, because the student is the one who asked it.  The
        # groups are what make both possible: they say which English
        # words stand for which Bangla words, so the passage can cover
        # a Bangla word by saying it in English, and the retrieval can
        # search for the English words at all.
        #
        # The glossary is read first.  It is free and offline and it
        # covers the closed set of terms a university student asks
        # about; the model is asked only for the words the glossary does
        # not have.
        groups: dict[str, list[str]] = {}
        search_query = question
        gate_query: str | None = None
        bangla_question = bilingual.is_bangla_question(question)
        romanized_groups = bilingual.banglish_groups(question)
        if bangla_question or romanized_groups:
            groups = bilingual.bangla_groups(question) if bangla_question else {}
            if bangla_question and bilingual.glossary_coverage(question) < bilingual.MIN_GLOSSARY_COVERAGE:
                extra = self._gloss_with_model(question)
                if extra:
                    groups = bilingual.merge_groups(groups, extra)
            groups = bilingual.merge_groups(groups, romanized_groups)
            if groups:
                search_query = bilingual.reading_from_groups(question, groups)
                # The gate judges the question the student wrote.
                gate_query = question

        # The extra keywords are only passed when they carry something.
        # An English question needs none of them, and a retriever that
        # does not know about them -- a stub in a test, a retriever from
        # an older version -- must still work.
        search_kwargs: dict[str, Any] = {}
        if gate_query is not None:
            search_kwargs["gate_query"] = gate_query
        if groups:
            search_kwargs["gate_groups"] = groups

        # The kind of schedule is part of the subject, and a follow-up
        # often leaves it out.  "only for my courses" and "I want theory"
        # were answered from the **laboratory** schedule, because the
        # question said nothing about which schedule and the turn before
        # had said "theory".
        #
        # So the kind is taken from the conversation when the question
        # does not name one, and the word is added to the *retrieval*
        # query -- the gate still judges the words the student actually
        # wrote, and nothing else about the question is changed.
        kind = question_kind(question) or loose_kind(question)
        if not kind and history is not None and history.has_history:
            kind = _kind_from_history(history)
            if kind:
                search_query = f"{search_query} {KIND_WORDS.get(kind, '')}".strip()

        # The register and the topics are read here, because a course
        # named by its number alone is searched for by its code.
        register = list(getattr(personal, "register", None) or [])
        topics = set(getattr(personal, "topics", None) or [])

        # A course named by its number alone is searched for by its code.
        #
        # "my marks 403" is "my CSE403 marks" with the letters left off,
        # and the teacher's sheet writes "CSE403-17 ..." on every row --
        # so a search for "403" on its own never reaches the student's
        # own row of it.  The code comes from the **register**: it is the
        # course of the running semester, which is what the question
        # means.
        #
        # The number is read only where the question is about a result.
        # "Room 403" is a room, and a room is not a course.
        named_course = ""
        if "results" in topics:
            from .. import personal as personal_layer

            named_course = personal_layer.the_course_of_a_bare_number(
                question,
                [
                    (
                        str(getattr(course, "code", "") or ""),
                        str(getattr(course, "semester", "") or ""),
                    )
                    for course in register
                ],
            )
        if named_course:
            search_query = f"{search_query} {named_course}".strip()
            # The gate judges the question with the number written as the
            # course: the student said "403" and the corpus writes
            # "CSE403", and judging the student on a word the corpus
            # never uses is how a question with the answer in it is
            # refused.
            gate_query = personal_layer.with_the_course_named(
                gate_query if gate_query is not None else question, named_course
            )
            # The extra keywords were put together before the course was
            # known, so the gate query is handed over here as well.
            search_kwargs["gate_query"] = gate_query

        # A question about a **day**: "what do I need to study tomorrow?"
        #
        # The document says "13 Dec", not "tomorrow" -- so searching for
        # the word the student used finds every official page that
        # happens to say "study" and never reaches the plan.  The date
        # the word means is added to the search, and the gate judges the
        # question with the word replaced by that date: the plan is
        # asked about the day it actually names.
        question_day = the_day_in(question)
        question_when = the_date_named(question_day)
        model_day_words = ""
        if question_day and question_when:
            model_day_words = _day_words(question_when)
            search_query = f"{search_query} {model_day_words}".strip()
            gate_query = question_day.as_gate(
                gate_query if gate_query is not None else question, model_day_words
            )
            search_kwargs["gate_query"] = gate_query

        # A question about a **numbered** day: "What is on Day 2?"
        #
        # A plan laid out by numbered days is asked about by its number
        # as often as by its date, and the number is in the question in
        # the same words the document uses -- "Day 2: Mon 14 Dec".  So
        # the number is searched for as it is written, and the gate
        # judges the words the student actually used.
        numbered_day = the_numbered_day(question)
        if numbered_day:
            search_query = f"{search_query} Day {numbered_day}".strip()
            search = self.retriever.search(search_query, top_k=top_k, **search_kwargs)
        else:
            search = self.retriever.search(search_query, top_k=top_k, **search_kwargs)

        # The rescue.  The question on its own did not retrieve enough
        # evidence.  If it reads as a follow-up, try once more with the
        # subject of the previous turn added to the *retrieval* query.
        # The gate still judges the words the student actually used, and
        # it is held to a slightly higher bar, because a widened search
        # has to work harder to earn the right to answer.
        if not search.sufficient and follow_up and history is not None:
            terms = history.context_terms()
            if terms:
                widened_query = f"{search_query} {' '.join(terms)}"
                # A question made entirely of function words has no
                # content of its own to judge, so in that case the
                # widened query is what gets judged.
                gate = gate_query or question
                if not content_tokens(gate):
                    gate = widened_query
                rescue = self.retriever.search(
                    widened_query,
                    top_k=top_k,
                    gate_query=gate,
                    min_coverage=0.6,
                    **({"gate_groups": groups} if groups else {}),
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
        personal_question = bool(getattr(personal, "personal_question", False))
        # A question about neither the university, nor the student, nor
        # the world: a poem, a recipe, a joke.  It is answered with a
        # redirect, and the web is not asked for it.
        #
        # A question that is about the student, or that continues a
        # conversation about a schedule, is not off topic -- "only 18"
        # says nothing at all on its own and is about whatever the
        # student was just shown.
        off_topic = scope.is_off_topic(question) and not personal_question and not kind
        # **A question that names another institution is not answered
        # with this university's own documents.**  "How does the
        # grading system work at MIT?" was answered with the
        # student's CSE401 document quoted back at them, because its
        # content words matched the document's rows by chance.  The
        # refusal says what this assistant is for; the documents are
        # still retrieved, so the model can answer when the question
        # is about this university after all.
        other_institution = scope.names_another_institution(
            question
        ) and not personal_question
        signed_out = bool(getattr(personal, "signed_out", False))
        personal_record_question = bool(
            getattr(personal, "personal_record_question", False)
        )
        # A question about the contents of one of the student's own
        # services.  The corpus holds no such contents, so it is not
        # offered for the question.
        service_question = bool(getattr(personal, "service_question", False))

        # --- the register, checked against the schedules ---
        # The university publishes one schedule for everybody.  The row of
        # a student's own exam routine is only theirs if the SIMS register
        # says so, and that join is made here rather than left to the
        # model: a model asked to compare twelve rows of a table with a
        # list of course codes picks the wrong one.
        #
        # The join is only made when the question is about a schedule or
        # an exam.  It is a passage of some length, and a student asking
        # about their fees should not have their class schedule read out
        # to them beside the answer.
        cross_checked = ""
        # The documents whose rows are not the student's.  The fallback
        # quotes a row out of one of them when the model declines, and a
        # quoted row without this warning reads as though it were the
        # student's own.
        not_theirs: set[str] = set()
        if register and not signed_out and topics & {"schedule", "exam", "courses"}:
            chunks = getattr(self.retriever, "index", None)
            chunks = list(getattr(chunks, "chunks", []) or [])
            rows = mark_rows(rows_from_chunks(chunks), register)
            # The student's own class schedule comes out of their record
            # rather than out of the index, so it is joined separately.
            own_rows = mark_rows(
                list(getattr(personal, "schedule_rows", None) or []), register
            )
            # And so do their exam rows.  The record is read now and a
            # document is a copy made earlier, so when the two say
            # different things about the same exam the record is the one
            # that is current -- and an exam can be moved.
            record_rows = parse_record_rows(
                getattr(personal, "exam_rows", None) or []
            )
            cross_checked = cross_check_passage(
                rows, register, own_rows=own_rows, record_rows=record_rows
            )
            for row in rows:
                if not row.on_register and row.document:
                    not_theirs.add(row.document)
            if cross_checked:
                personal_sources = list(personal_sources) + [
                    _personal_source(
                        len(personal_sources) + 1,
                        "Your register, checked against your schedules",
                        cross_checked,
                        "SIMS",
                    )
                ]

        # The results of the open-web search, when one was made.  They are
        # external: somebody else's words, with their URL, and never the
        # university's own.
        web_results: list[Any] = []
        # Whether the web was asked at all, and what it said.  A search
        # that failed and a search that held nothing are different
        # things, and the student is told which one happened.
        web_attempted = False
        web_error = ""
        #: Whether the evidence came from a page that had been read
        #: before, rather than from a page that has just been fetched.
        web_remembered = False

        # --- the open web ---
        #
        # Some questions are not the university's to answer: what other
        # universities charge, what the news is, how the weather is
        # doing in Dhaka today.  For those the web is consulted.
        #
        # The web is consulted **first** for those, and the corpus is
        # consulted as well.  That order matters, and it is the opposite
        # of what it looks like.  The corpus is the university's own
        # documents, so for a question about the world outside the
        # university it is the wrong source; and the gate often opens on
        # it anyway, because a university website mentions "Bangladesh"
        # and "universities" on nearly every page.  The gate opening on
        # those passages was enough for the model to be handed them and
        # to decline -- "I could not find that in the Presidency
        # University documents I have" -- and the web was never asked.
        #
        # The decision to search at all is made **in code** --
        # :func:`campus_pu.integrations.websearch.question_is_external`
        # -- so a model cannot decide to go and look something up that
        # the university is the authority on.  A question about this
        # university, or about this student, is never searched.
        #
        # A web result is evidence like any other passage, and it is
        # labelled as external so that a citation can say whose words
        # they are.
        if not signed_out:
            # A question about the student is never searched: the
            # record holds it, and a web page cannot hold one student's
            # CGPA.  A question about this university's own rules is
            # never searched either -- the university is the authority
            # on itself, and the search answers about *other*
            # universities, which is how "the admission requirements
            # for CSE" came back with Harvard's.
            #
            # The question that is judged is the one the **retrieval**
            # read, so a Bangla question is judged by its English
            # reading.  "মেডিকেল সেন্টারের জরুরি নম্বর কত?" -- what is
            # the medical centre's emergency number? -- is a question
            # about this university's medical centre, and the search
            # would have answered it with the national emergency
            # hotlines.
            web_question = search_query or question
            # A question about this university is searched too, but only
            # when the university's own documents did not answer it.
            # The corpus comes first and the corpus passages are still
            # what the student is given when they hold the answer; what
            # is new is that a question the corpus cannot answer is
            # not refused when the web holds one.
            gap = not search.sufficient and not personal_sufficient

            # --- the page that was read before ---
            #
            # A question the university does not publish was answered from
            # the open web, and the page it was answered from was kept.
            # The next time the same question comes, that page is used
            # again instead of the web being searched for a second time:
            # the student is given the **same** address, and the answer
            # does not depend on whether the search engine is up.
            #
            # The scope is the same scope the search had: a page about this
            # university is remembered, and a question about the world is
            # not answered from one.  A remembered page is labelled **E**,
            # beside the corpus's own passages, because a page from the
            # open web is somebody else's words whoever read it.
            #
            # A remembered page does **not** depend on the web switch: it
            # has already been read, and a student who turns the web off
            # still deserves the answer PUPA already has.
            remembered = [
                note
                for note in (getattr(personal, "web_notes", None) or [])
                if isinstance(note, dict) and note.get("url")
            ]
            if (
                remembered
                and gap
                and not personal_question
                and not off_topic
                and websearch.question_is_external(
                    question,
                    personal=personal_question,
                    reading=web_question,
                    gap=True,
                )
            ):
                web_results = [web_memory.as_result(note) for note in remembered]
                web_remembered = True
            elif (
                self.web_search_enabled
                and not personal_question
                and not off_topic
                and websearch.question_is_external(
                    question,
                    personal=personal_question,
                    reading=web_question,
                    gap=gap,
                )
            ):
                found = websearch.search(
                    websearch.search_query_for(question, reading=web_question)
                )
                web_attempted = True
                web_error = found.error or ""
                if found.ok:
                    web_results = list(found.results)

        # --- the arithmetic ---
        #
        # "If I take three more courses at three credits each, how many
        # credits will I have?" is a calculation over the register, and
        # the register's credit column is already in hand.  The sum is
        # made here, in code, and the result is handed to the model as
        # evidence like any other passage.  The model is not asked to do
        # the arithmetic: a model shown three numbers and asked to add
        # them is not reliable at adding them, and a credit total that
        # is off by three is a wrong answer that looks right.
        #
        # A calculation needs a record to be calculated from.  Without
        # one there is nothing to compute and the question is answered
        # the ordinary way.
        calculation_source: dict[str, Any] | None = None
        if not signed_out:
            # The dates to count to are in the schedule rows of the
            # documents, not in SIMS: SIMS's own exam page lists the
            # menu, and the routine that carries the dates is the one
            # the student uploaded or the university published.
            chunk_list = getattr(self.retriever, "index", None)
            chunk_list = list(getattr(chunk_list, "chunks", []) or [])
            document_rows = [row.text for row in rows_from_chunks(chunk_list)]
            calc = calculate(
                question,
                register_rows=list(getattr(personal, "register_rows", None) or []),
                fee_rows=list(getattr(personal, "fee_rows", None) or []),
                profile_values=list(getattr(personal, "profile_values", None) or []),
                exam_rows=document_rows,
                document_rows=document_rows,
                schedule_rows=[
                    str(getattr(row, "text", "") or "")
                    for row in (getattr(personal, "schedule_rows", None) or [])
                ],
            )
            if calc is not None:
                calculation_source = {
                    "label": calc.label,
                    "document": "Your own record, calculated",
                    "authority": "personal",
                    "text": calc.text,
                    "citation": calc.summary,
                }
                personal_sources = list(personal_sources) + [
                    _personal_source(
                        len(personal_sources) + 1,
                        "Your own record, calculated",
                        calc.text,
                        "SIMS",
                    )
                ]

        # --- the source set the model will see ---
        # The personal record comes first: for a personal question it is
        # the most specific evidence there is, and the corpus passages
        # beside it are the general rules.  Corpus passages are only
        # offered when the corpus passed its own gate -- passages the
        # gate rejected are not about the question, and putting them in
        # front of the model would only invite it to quote them.
        hits = search.hits[: self.settings.max_sources_shown] if search.sufficient else []

        # The contents of a service are not in the university's printed
        # documents.  A question about what the group said, or what is
        # in the student's own Classroom, is answered from that service;
        # the corpus is not offered for it, because all it can offer is
        # the admissions pages -- and the answer's source list said
        # "Masters Program ভর্তি" under a question about a group's
        # messages.
        if service_question:
            hits = []

        # The passage the university filed under a heading that matches
        # the question goes first.
        #
        # "What are the admission requirements for CSE?" was answered
        # with a careers page whose heading said "Requirements" -- a
        # page of job advertisements that happened to mention CSE --
        # while the passage the university filed under "Required
        # Documents at Time of Admission" sat at number six.  A heading
        # is what the university itself filed the passage under, and it
        # is a better guide than the score.
        #
        # The heading match replaces the last passage rather than adding
        # to the set, so the prompt does not grow.
        heading_matches = list(getattr(search, "heading_matches", None) or [])
        heading_match = None
        if heading_matches and search.sufficient:
            shown = {hit.chunk.chunk_id for hit in hits}
            # The **best** heading match is the one whose heading covers
            # the most of the question, and the best of those is the one
            # with the strongest evidence behind it.  The list is already
            # in that order.
            #
            # The rule used to take the best heading match that was *not*
            # already in the cut -- the one the fusion had left outside --
            # and the passages already in the cut were never considered.
            # "What is the tuition fee for CSE?" was answered with the
            # Business Administration's fee table: the CSE table was the
            # best passage *and* the passage filed under "Tuition Fees &
            # Waiver", but it was in the cut, so it was skipped, and the
            # next department's table was shown on its own instead.
            heading_match = heading_matches[0]
            if heading_match.chunk.chunk_id in shown:
                # Already in the cut: the heading channel reorders the
                # evidence, it does not swap it for something else.
                hits = [heading_match] + [
                    hit
                    for hit in hits
                    if hit.chunk.chunk_id != heading_match.chunk.chunk_id
                ]
            else:
                if len(hits) >= self.settings.max_sources_shown:
                    hits = hits[: self.settings.max_sources_shown - 1]
                hits = [heading_match] + list(hits)

            # When the heading covers **most** of the question, the
            # heading-matched passage is the evidence, and the
            # passages that merely share a word are noise.
            #
            # The noise was not harmless: "What are the admission
            # requirements for CSE?" was answered out of a careers
            # page headed "Requirements" -- a page of job
            # advertisements that happened to mention CSE -- while
            # the passage filed under "Required Documents at Time
            # of Admission" was the answer.  A model asked to choose
            # between them chose the one with the literal word in
            # it, every time.
            #
            # So the passage the university filed under the matching
            # heading is shown on its own, and the model is asked
            # about it.  It can still refuse, if the passage does
            # not answer the question -- that is what the refusal
            # is for.
            #
            # A heading says what a passage is *about*, not which
            # subject it is about: every department files its fees
            # under "Tuition Fees & Waiver".  A heading match that
            # is about a different subject is not shown on its own,
            # however good its heading is -- it is shown alongside
            # the passages that are.
            if (
                heading_match.heading_coverage >= HEADING_ALONE
                and self._evidence_leads(heading_match, hits)
            ):
                hits = [heading_match]

        # A taught document's block for **that day** is kept.
        #
        # The heading rule above shows one passage on its own when its
        # heading covers the question -- and a heading that says "Why
        # Study With Us" covers "study", which is half of "what should I
        # study tomorrow".  So the one passage shown was an official
        # page about studying, and the student's own timetable -- the
        # document that actually answers the question -- was cut out of
        # the evidence before the model ever saw it.
        #
        # A passage of the student's own material that names the day
        # the question is about is put first, and the heading match is
        # kept beside it: the plan is the answer, and the heading is
        # context.  Only the student's own material gets this, because
        # only theirs is laid out by day.
        if model_day_words:
            own_day = self._the_day_block(hits, question_when)
            if own_day is not None:
                # That day's block **alone**.
                #
                # Keeping the heading match beside it, as this used to
                # do, put the neighbouring days of the plan in front
                # of the model beside the answer -- and on a day the
                # plan does not cover, it put them there *instead* of
                # an answer, so the student was shown another day's
                # work as though it were that day's.  A question about
                # one day is answered by that day's block or not at
                # all.
                hits = [own_day]
            elif hits:
                # No block of the student's own material names this
                # day.  Showing the neighbouring days would answer a
                # question about a different day, so the evidence is
                # emptied and the refusal below stands.
                hits = []

        # A taught document's block for a **numbered** day is kept, the
        # same way.
        #
        # "What is on Day 2?" names no date, so the rule above never
        # fires, and the heading channel shows the day's heading on its
        # own -- a heading with nothing under it, which the model then
        # quotes back as though it were an answer.  The block headed
        # with that number is put first, and its content chunk with it,
        # so the model is shown the day's work and not only its name.
        if numbered_day:
            own_numbered = self._the_numbered_block(hits, numbered_day)
            if own_numbered is not None and hits:
                hits = [own_numbered]
            elif not model_day_words and hits:
                hits = []

        # The student's own row in a sheet is the answer to a question
        # about their own mark -- and the rest of the sheet is noise.  It
        # holds a row for every student of the class, and the model had to
        # pick one out of thirty: from **two copies** of the same sheet,
        # one of them posted before the mark was written in.  So it
        # quoted the name of the file, or it refused.
        #
        # So for a question about the student's own mark in a course the
        # question names, the passage shown is that row, under the name of
        # the document it came from.  The row is in the passage, so the
        # citation still points at the file, and the rest of the sheet was
        # never about the student.
        own_row_hit: SearchHit | None = None
        own_row_block = ""
        if (
            personal_question
            and "results" in topics
            and named_course
            and str(getattr(personal, "student_id", "") or "")
        ):
            found = self._the_student_s_own_row(
                [(position, hit) for position, hit in enumerate(hits)],
                str(getattr(personal, "student_id", "") or ""),
                code=named_course,
            )
            if found is not None:
                _, own_row_hit, own_row_block = found
                hits = [own_row_hit]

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

        # The corpus passages, gathered before they are labelled: a
        # figure that the university publishes in two versions is only a
        # conflict when both versions are in front of the model, and the
        # note that resolves it has to be added to the passage that
        # carries the odd one.
        corpus_bodies: list[tuple[str, str, Any]] = []
        for position, hit in enumerate(hits, start=1):
            body = _source_body(hit)
            if own_row_hit is not None and hit.chunk.chunk_id == own_row_hit.chunk.chunk_id:
                # The title is what makes the passage answerable -- "my
                # marks" is a question about a file -- and the row is what
                # the file says.  Both, and nothing else.
                body = f"{hit.chunk.title}\n{own_row_block}".strip()
            # A heading chunk alone answers nothing.  A taught document
            # laid out by day is chunked heading-then-content, so a hit
            # that is only the day's heading ("Day 2: Mon 14 Dec") shows
            # the model a heading with nothing under it, and the model
            # answers with the heading.  The chunk that follows it in
            # the same document is that day's content, so it is shown
            # beside it -- and only that chunk: the one after that is
            # the next day, and quoting it would put another day's work
            # in front of the student as today's.
            if (
                (hit.chunk.authority or "").strip().lower() in SUPPLIED_AUTHORITIES
                and _the_first_chunk(hit.chunk)
            ):
                follower = self._following_chunk(hit)
                if follower is not None:
                    body = body + "\n\n" + _source_body(follower)
            corpus_bodies.append((f"S{position}", body, hit))
        bodies = [body for _, body, _ in corpus_bodies]
        figure_notes = figures.notes_for(bodies)
        day_notes = _day_notes(question, bodies)

        for position, (label, body, hit) in enumerate(corpus_bodies):
            note = figure_notes.get(position) or day_notes.get(position)
            if note:
                body = f"{body}\n\n{note}"
            if own_row_hit is not None and hit.chunk.chunk_id == own_row_hit.chunk.chunk_id:
                # The student's own row is the most specific evidence there
                # is, so it is the **first** thing the model reads.  The
                # record's own passage says the transcript holds no grade
                # for the course -- true, and the reason the row was
                # looked for -- and a model that reads that first opens
                # its answer with the absence of a grade and gives the
                # mark second.
                labelled.insert(0, (label, body))
            else:
                labelled.append((label, body))
            source_map[label] = body
            source_payloads.append(_source_payload(hit, label))

        # The web results come last, and they are labelled E1, E2 ...
        # The letter says what they are: an **e**xternal source, not the
        # university's own words.  They are never counted as official.
        for position, result in enumerate(web_results, start=1):
            label = f"E{position}"
            body = result.as_text()
            labelled.append((label, body))
            source_map[label] = body
            source_payloads.append(
                {
                    "label": label,
                    "document": result.title or result.source,
                    "authority": "external",
                    "url": result.url,
                    "text": body,
                    "citation": f"{result.source} -- external, not the university's own words",
                }
            )

        # The heading the university filed the first passage under, when
        # the retrieval found one that matches the question.  The hint
        # tells the model which source to start from; it does not tell
        # it what the answer is.
        # The question the **model** is given is the student's question
        # with its spelling put right.  The gate still judges the words
        # the student actually used -- this is only about what the model
        # reads.
        #
        # A misspelling is not only a retrieval problem.  The model
        # reads the question as well as the passages, and a model that
        # cannot read the question decides it does not know what is
        # being asked: "What is the requirment for taking admission?"
        # was refused with the answer in the passages, and the same
        # passages were answered when the word was spelled correctly.
        model_question = asked_question(question)
        vocabulary = getattr(self.retriever, "vocabulary", None)
        repair_text = getattr(vocabulary, "repair_text", None)
        if callable(repair_text):
            try:
                model_question = repair_text(model_question) or model_question
            except Exception:  # noqa: BLE001 - a repair is not worth a failure
                model_question = model_question

        heading_hint = ""
        if heading_match is not None:
            section = heading_label(heading_match.chunk).strip()
            if section:
                heading_hint = f"[S1] ('{section}')"

        multi_part = question_has_parts(question)
        # The day it is, when the question asks about *when*.
        today = _today_line()
        prompt = build_grounded_prompt(
            model_question,
            labelled,
            conversation_block or None,
            multi_part=multi_part,
            heading_hint=heading_hint,
            today=today,
        )

        return PreparedAnswer(
            question=question,
            search=search,
            prompt=prompt,
            source_map=source_map,
            source_payloads=source_payloads,
            hits=list(hits),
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
            personal_question=personal_question,
            signed_out=signed_out,
            personal_record_question=personal_record_question,
            off_topic=off_topic,
            other_institution=other_institution,
            multi_part=multi_part,
            kind=kind,
            language=language,
            service_question=bool(getattr(personal, "service_question", False)),
            groups=groups,
            not_theirs=not_theirs,
            register_codes=register_codes(register),
            register=list(register),
            student_id=str(getattr(personal, "student_id", "") or ""),
            named_course=named_course,
            topics=sorted(topics),
            web_sources=list(web_results),
            web_attempted=web_attempted,
            web_error=web_error,
            web_remembered=web_remembered,
        )

    def _refusal(self, prepared: PreparedAnswer) -> Answer:
        """The gate said no.  The model was never called."""

        if prepared.signed_out:
            reason = "you are signed out, and this question is about your own record"
        elif getattr(prepared, "off_topic", False):
            reason = "this question is not about the university, your record or the world"
        elif prepared.personal_question:
            reason = (
                "this question is about your own record, and the record did "
                "not answer it"
            )
        else:
            reason = prepared.search.reason

        return Answer(
            question=prepared.question,
            text=self._refusal_text(prepared),
            refused=True,
            refusal_reason=reason,
            confidence=prepared.search.confidence,
            # A refusal shows no sources.  The list under an answer means
            # "this is the evidence for what you were told", and a
            # refusal is not evidence for anything -- a refusal whose
            # sources showed a classmate's marksheet read as though the
            # marksheet were the answer.  The documents that were looked
            # at and set aside stay in the retrieval list above, for
            # anyone who wants to see what was considered.
            sources=[],
            retrieved_documents=prepared.retrieved_documents,
            retrieved_texts=prepared.retrieved_texts,
            retrieved_chunk_ids=prepared.retrieved_chunk_ids,
            retrieval=prepared.search.to_dict(),
            follow_up=prepared.follow_up,
            context_used=prepared.context_used,
            personal=prepared.personal_sufficient,
            personal_notes=prepared.personal_notes,
            personal_question=prepared.personal_question,
            signed_out=prepared.signed_out,
            web_remembered=prepared.web_remembered,
        )

    def _carry_the_note(self, text: str, prepared: PreparedAnswer) -> str:
        """Put the record's own note into the answer when it was left out.

        The model writes the answer, and a model told to explain a page
        that would not open will say what went wrong and leave out the
        one thing the student can do about it.  The note is the record's
        own words and the instruction is in it, so the note goes into
        the answer when the answer does not carry the instruction
        already.

        It is only the note that is added: what the model wrote is what
        the student reads first, and it is usually the better sentence.
        """

        notes = [
            str(note).strip()
            for note in (getattr(prepared, "personal_notes", None) or [])
            if str(note).strip()
        ]
        missing = [note for note in notes if "could not be read" in note]
        if not missing:
            return text
        if any(SIGN_IN_AGAIN in note and SIGN_IN_AGAIN in text for note in missing):
            return text
        # **A note the answer already says is not added again.**
        #
        # The model is shown the note, and it often repeats it: "The
        # exam page of your SIMS could not be read (nothing was found
        # there)." came out of the model *and* out of here, so the
        # reply carried it twice.  And the copy the model wrote has no
        # citation, so the interface warned about a sentence the
        # student did not need to be warned about.
        #
        # The note is the record's own words and the model was shown
        # them, so it says them the same way.
        carried = [
            note
            for note in missing
            if not self._the_note_is_already_said(note, text)
        ]
        if not carried:
            return text
        return (text + "\n\n" + "\n".join(carried)).strip()

    @staticmethod
    def _the_note_is_already_said(note: str, text: str) -> bool:
        """Does the answer already carry this note?

        The whole note counts, and so does the note without the
        bracketed reason: a model that repeats the note usually repeats
        the sentence and drops the parenthesis.
        """

        def plain(value: str) -> str:
            value = re.sub(r"\([^)]*\)", " ", value.lower())
            value = re.sub(r"[^a-z0-9 ]+", " ", value)
            return " ".join(value.split())

        said = plain(text)
        if not said:
            return False
        whole = plain(note)
        if whole and whole in said:
            return True
        core = plain(note.split("(")[0])
        return bool(core) and core in said

    @staticmethod
    def _answer_in_bangla(prepared: PreparedAnswer) -> bool:
        """Is this answer to be in Bangla?

        The ordinary rule is the question's own language.  The student
        can overrule it -- "give the reply in English" is the previous
        question asked again, and the answer is English even though the
        question was Bangla -- and then the answer, and the refusal
        that stands in for it, are in the language they asked for.
        """

        language = str(getattr(prepared, "language", "") or "").strip().lower()
        if language == "english":
            return False
        if language == "bangla":
            return True
        return bilingual.is_bangla_question(
            getattr(prepared, "question", "") or ""
        )

    def _refusal_text(self, prepared: PreparedAnswer) -> str:
        """The refusal that fits the question.

        A question about the student's own record is not refused with
        the corpus's words.  The corpus refusal says the question was
        not in the university's documents and points at the
        Controller's Office, which is the wrong building for a student
        whose own SIMS page is missing something.

        And a question asked in Bangla is refused in Bangla: a refusal
        in a language the student cannot read does not tell them
        anything, and the refusal is the answer they get when the
        corpus is silent.
        """

        bangla = self._answer_in_bangla(prepared)
        if getattr(prepared, "other_institution", False):
            # **A question that names another institution is not
            # answered with this university's own documents.**  The
            # refusal says what this assistant is for, in the
            # language the question was asked in.
            return (
                BANGLA_OTHER_UNIVERSITY_REFUSAL_TEXT
                if bangla
                else OTHER_UNIVERSITY_REFUSAL_TEXT
            )
        if getattr(prepared, "off_topic", False):
            # Neither of the other two refusals fits: nothing was looked
            # up and nothing was missing.  This one says what the
            # assistant is for.
            return OFF_TOPIC_TEXT
        if getattr(prepared, "web_attempted", False) and not prepared.web_sources:
            # The web was asked and did not answer.  That is a fault
            # here, and the corpus refusal would hide it behind a fact
            # about the university's documents.
            return WEB_FAILED_TEXT
        if prepared.signed_out:
            return BANGLA_SIGNED_OUT_REFUSAL_TEXT if bangla else SIGNED_OUT_REFUSAL_TEXT
        if prepared.personal_question:
            return self._personal_refusal_text(prepared, bangla)
        return BANGLA_REFUSAL_TEXT if bangla else REFUSAL_TEXT

    def _personal_refusal_text(self, prepared: PreparedAnswer, bangla: bool) -> str:
        """The refusal for a question about the student's own record.

        Two things are decided here, and both of them are about telling
        the student the truth.

        The first is which sentence to open with.  "I could not find
        that in your own record" is the wrong sentence when the record
        was found and the page would not open -- the question *is* in
        the record, and something between the assistant and the page is
        in the way.

        The second is the note.  The note goes into the answer as well
        as under it: the note under it is a box on the page, and an
        answer is also read in a terminal, in a chat on the phone and
        in a message on WhatsApp, where the box is not there.  The note
        says which page could not be read and why, and it says the one
        thing the student can do about it.
        """

        notes = [
            str(note).strip()
            for note in (getattr(prepared, "personal_notes", None) or [])
            if str(note).strip()
        ]
        unreadable = any("could not be read" in note for note in notes)
        if unreadable and not bangla:
            text = RECORD_UNREADABLE_TEXT
        else:
            text = BANGLA_PERSONAL_REFUSAL_TEXT if bangla else PERSONAL_REFUSAL_TEXT
        if notes:
            text = text + "\n\n" + "\n".join(notes)
        return text

    @staticmethod
    def _system_prompt(prepared: PreparedAnswer) -> str:
        """The system prompt this answer needs.

        A question answered from the open web is a different kind of
        question from one answered from the university's own documents,
        and the sentence the model may say when it cannot answer has to
        say so.

        The model was told, once, to answer "I could not find that in
        the Presidency University documents I have" when the sources did
        not hold the answer.  It then said exactly that -- about the
        weather in Dhaka, while it was holding the weather in Dhaka in
        its hand.  A model that follows instructions cannot do better
        than the instruction allows, so the web gets a prompt whose
        refusal is about the web and whose rule 9 says that a page from
        the open web is an answer.

        A question answered from the university's own documents keeps the
        original prompt, byte for byte: its measured behaviour must not
        move because the web learned to answer.
        """

        language = str(getattr(prepared, "language", "") or "")
        if prepared.web_sources:
            return system_prompt_in(language, SYSTEM_PROMPT_EXTERNAL)
        if _has_coursework(prepared):
            # The coursework is not the record.  The model was told, in
            # rule 9, what those sources are for -- otherwise it read
            # them as more of the student's facts and declined a question
            # they answered.
            return system_prompt_in(language, SYSTEM_PROMPT_COURSEWORK)
        return system_prompt_in(language, SYSTEM_PROMPT)

    @staticmethod
    def _evidence_leads(heading_match: SearchHit, hits: list[SearchHit]) -> bool:
        """Is the heading-matched passage as good a match as the best one?

        A heading says what a passage is *about*.  It does not say which
        subject the passage is about, and every department files its fees
        under the same heading -- "Tuition Fees & Waiver" -- so a heading
        match with a perfect heading can still be the wrong department's
        table.

        The evidence behind the passage settles it.  A passage that the
        lexical index rates almost as well as the best passage is about
        the same thing the question is about; one that is much further
        down is about something else that shares a heading.  The latter
        is shown beside the others, never on its own.
        """

        if not hits:
            return True
        best = max(hit.lexical_score for hit in hits)
        if best <= 0.0:
            return True
        return heading_match.lexical_score >= 0.75 * best

    def _distinctive_words(self, tokens: list[str]) -> list[str]:
        """The words of a question that the corpus holds least of.

        A question is pinned down by its rare words.  "CSE322" is in a
        handful of passages and "exam" is in a hundred, so a passage
        that carries "CSE322" is about the question and a passage that
        carries only "exam" is in the same neighbourhood of it.  The
        lexical index counts the passages, so it can say which is which.

        When the index cannot say -- no lexical index, or none of the
        words in it -- every word is taken as distinctive, which is the
        older, looser rule.
        """

        bm25 = getattr(self.retriever, "bm25", None)
        if bm25 is None:
            return list(tokens)

        scored = [(bm25.idf(token), token) for token in tokens]
        known = [pair for pair in scored if pair[0] > 0]
        if not known:
            return []
        best = max(score for score, _ in known)
        return [token for score, token in known if score >= best * 0.8]

    def _register_overlap(
        self,
        entries: list[tuple[int, SearchHit]],
        register_codes: list[str],
    ) -> int:
        """How many of the student's own courses this document is about.

        A student uploads their own programme's schedule and somebody
        else's programme's schedule, and both of them answer "when is my
        final exam".  Only one of them is about the courses on the
        register, and the other is another student's timetable.
        """

        if not register_codes:
            return 0
        text = " ".join((hit.chunk.text or "") for _, hit in entries).upper()
        return sum(1 for code in register_codes if code.upper() in text)

    def _rank_documents(
        self,
        by_document: dict[str, list[tuple[int, SearchHit]]],
        register_codes: list[str],
    ) -> list[list[tuple[int, SearchHit]]]:
        """The candidate documents, the student's own programme first.

        The order the documents came in is kept within each group, so a
        document that says nothing about the register is still chosen in
        the order the index gave it.
        """

        scored = [
            (
                self._register_overlap(entries, register_codes),
                index,
                entries,
            )
            for index, entries in enumerate(by_document.values())
        ]
        scored.sort(key=lambda item: (-item[0], item[1]))
        return [entries for _, _, entries in scored]

    def _the_day_block(self, hits: list[Any], when: Any) -> Any:
        """The student's own passage that names this day, if there is one.

        A taught document laid out by date -- a study plan, a routine,
        a diary -- answers a question about a day from the block
        headed with that day.  The block is the student's own material,
        so it is only ever one of theirs that is returned, and only
        when it names the date the question is about.

        ``when`` is the date itself, resolved before the search: the
        words of a date ("14 Dec Mon") name no relative day, so
        re-resolving them would find nothing and the check would fall
        back to matching any word of the date anywhere in the passage
        -- which is how another day's block, mentioning this date in
        passing, was put first.
        """

        for hit in hits:
            chunk = getattr(hit, "chunk", None)
            if chunk is None:
                continue
            if (getattr(chunk, "authority", "") or "").strip().lower() not in (
                SUPPLIED_AUTHORITIES
            ):
                continue
            text = f"{chunk.section or ''}\n{chunk.text or ''}"
            if self._block_names_day(text, when):
                return hit
        return None

    def _the_numbered_block(self, hits: list[Any], number: int) -> Any:
        """The student's own passage headed with this numbered day.

        A plan laid out by numbered days -- "Day 1: Sun 13 Dec", "Day 2:
        Mon 14 Dec" -- is asked about by its number as often as by its
        date, and the number is in the heading in the same words the
        question uses.  Only the student's own material is returned,
        and only the passage whose own heading carries that number:
        another day's block mentioning "Day 2" in passing is not it.

        And when the headings carry dates rather than numbers, the
        number is the day's **place** in the document's own sequence:
        the second dated block is Day 2, whatever its heading says.
        That is how a student counts a plan whose days are dated --
        "Day 2" is the second day of it.
        """

        for hit in hits:
            chunk = getattr(hit, "chunk", None)
            if chunk is None:
                continue
            if (getattr(chunk, "authority", "") or "").strip().lower() not in (
                SUPPLIED_AUTHORITIES
            ):
                continue
            heading = f"{chunk.section or ''}".splitlines()[0] if chunk.section else ""
            text = f"{heading}\n{chunk.text or ''}"
            first = text.splitlines()[0] if text.splitlines() else ""
            if the_numbered_day(first) == number:
                return hit

        # No heading carries the number: count the dated blocks of the
        # student's own material in document order, and take the
        # ``number``-th.  The count is over distinct days, so a heading
        # chunk and the content chunk that follows it are one day, not
        # two.
        seen_days: list[Any] = []
        for position, hit in enumerate(hits):
            chunk = getattr(hit, "chunk", None)
            if chunk is None:
                continue
            if (getattr(chunk, "authority", "") or "").strip().lower() not in (
                SUPPLIED_AUTHORITIES
            ):
                continue
            day = the_day_in(f"{chunk.section or ''}\n{chunk.text or ''}")
            when = the_date_named(day)
            if when is None:
                continue
            if when in seen_days:
                continue
            seen_days.append(when)
            if len(seen_days) == number:
                return hit
        return None

    def _block_names_day(self, text: str, when: Any) -> bool:
        """Does this text name this date as its own heading?"""

        return names_this_day(text, when)

    def _supplied_passage(
        self, prepared: PreparedAnswer
    ) -> tuple[SearchHit, int, list[str], bool] | None:
        """The passage of the student's own document that answers the question.

        Three cases, and they want different passages.

        **The question names the document.**  "My lab exam routine" is
        a reference to the routine -- every content word of the question
        is in the name -- and the answer is the routine.  The passage
        to quote is the one with the most in it: the table of rows, not
        the heading above it.

        **The question names a course.**  "When is my EEE311 lab exam?"
        is answered by the row that holds EEE311 and by nothing else.
        The course in the question pins the row, and it pins it even
        when the student has a row of their own in the same document:
        the question is about EEE311, and answering with CSE471 is
        answering a different question.

        **The question is about something in it.**  Otherwise the row
        that carries the words is the answer, and where the student has
        a row of their own, that row comes first.

        The passage has to be the student's own material in all three
        cases, and the position is the place of the passage among the
        sources, so the citation label (``S1``, ``S2`` ...) can be
        worked out.

        And in the second and third cases the *document* has to hold the
        question before any of its rows can be quoted.  A row that
        carries one word of the question is not an answer to it: the LAB
        routine carries "examination" in its title, and that is not an
        answer to "how much is the exam fee?".

        The fourth thing that comes back is whether the quoted row is
        **the student's own**, because the warning about a row that is
        somebody else's is about the row and not about the document: a
        schedule holds a row for every course in the programme, and the
        student may be quoted a row of theirs from a document that also
        holds rows of other people's.
        """

        # The question as the **corpus** writes it.  A course named by
        # its number alone is written with its code -- "my marks 403" is
        # "my marks CSE403" -- and the sheet says "CSE403-17 ..." on
        # every row, so the document holds the question only when the
        # question is asked in the words the document uses.
        asked = prepared.question
        named_course = str(getattr(prepared, "named_course", "") or "")
        if named_course:
            from .. import personal as personal_layer

            asked = personal_layer.with_the_course_named(asked, named_course)

        # A question about a **day** is answered from that day's block
        # alone, if the student's own material has one.
        #
        # A plan laid out by date -- "Day 1: Sun 13 Dec", "Day 2: Mon 14
        # Dec" -- answers "what do I need to study tomorrow?" from the
        # block headed with tomorrow's date.  No other path may quote
        # from such a document for a day question: the document-named
        # path quotes the beginning of the document, and the covered
        # path quotes whatever block carries a word of the question,
        # so both would put another day's work in front of the student
        # as though it were that day's -- and on a day the document
        # does not cover, they would quote the whole plan as though it
        # answered a question it does not.
        #
        # So when the question names a day, the day's block is the only
        # passage this method may return, and when there is none, it
        # returns nothing and the refusal stands.
        day_when = the_date_named(the_day_in(prepared.question))
        numbered = the_numbered_day(prepared.question)
        if day_when or numbered:
            # The student's own days, in document order.
            day_hits = [
                (position, hit)
                for position, hit in enumerate(prepared.hits)
                if (hit.chunk.authority or "").strip().lower()
                in SUPPLIED_AUTHORITIES
            ]

            def _is_this_day(block: str) -> bool:
                if day_when and names_this_day(block, day_when):
                    return True
                if numbered:
                    first = (block or "").splitlines()[0] if block else ""
                    return the_numbered_day(first) == numbered
                return False

            for position, hit in day_hits:
                blocks = [
                    block.strip()
                    for block in (hit.chunk.text or "").split("\n\n")
                    if block.strip()
                ]
                for index, block in enumerate(blocks):
                    if _is_this_day(block):
                        quoted = [block]
                        if index + 1 < len(blocks):
                            quoted.append(blocks[index + 1])
                        return (
                            hit,
                            position,
                            quoted[:4],
                            self._blocks_own(
                                quoted[:4],
                                day_hits,
                                list(getattr(prepared, "register", None) or []),
                            ),
                        )
            return None

        tokens = [
            token
            for token in content_tokens(asked)
            if len(token) >= 3
            # A question word says how the question is put, not what it
            # is about, and no document answers "how much".
            and token not in bilingual.QUESTION_WORDS
        ]
        if not tokens:
            return None

        # A Bangla question is matched through its English reading.  The
        # student's own document is in English, and the glossary is what
        # says which of its words the question is asking about -- so the
        # words the document has to carry are the English ones.
        groups = prepared.groups or {}
        # The register with its sections.  It is what says which row of
        # a schedule is this student's.
        register = list(getattr(prepared, "register", None) or [])
        english_tokens: list[str] = []
        for token in tokens:
            for word in groups.get(token, ()):
                stemmed = stem(word)
                if len(stemmed) >= 3 and stemmed not in english_tokens:
                    english_tokens.append(stemmed)
        # Only the English words are used to find the distinctive word.
        # The Bangla words of the question are in one or two passages of
        # the corpus -- the Bangla pages -- which makes them look rare
        # and therefore distinctive, and they are in no English document
        # at all.
        match_tokens = english_tokens or tokens

        supplied = [
            (position, hit)
            for position, hit in enumerate(prepared.hits)
            if (hit.chunk.authority or "").strip().lower() in SUPPLIED_AUTHORITIES
        ]
        # A question that names a year is answered only by a document that
        # speaks of that year.  "Mid exam 2027" is not answered by a mark
        # sheet whose column happens to be headed "Mid Exam".
        years = re.findall(r"\b20[2-9]\d\b", prepared.question)
        if years:
            supplied = [
                (position, hit)
                for position, hit in supplied
                if any(
                    year in f"{hit.chunk.title}\n{hit.chunk.text}" for year in years
                )
            ]
        if not supplied:
            return None

        def blocks_of(hit: SearchHit) -> list[str]:
            return [
                block.strip()
                for block in (hit.chunk.text or "").split("\n\n")
                if block.strip()
            ]

        def matches(blocks: list[str]) -> list[str]:
            """The blocks that carry the words that pin the question down.

            Not any word of the question: the *distinctive* one.  "CSE322"
            is in a handful of passages and "exam" is in a hundred, so a
            passage that carries "CSE322" is about the question, and a
            passage that carries only "exam" is merely in the same
            neighbourhood.  The corpus knows which is which -- the
            lexical index counts them -- and the words are compared as
            words, not as pieces of words: "exam" is in "examination" as
            a piece of it, and a heading that says "LAB. FINAL
            Examination Schedule" has not answered a question about an
            exam.
            """

            wanted = set(self._distinctive_words(match_tokens))
            found = []
            if wanted:
                for block in blocks:
                    if wanted & set(tokenize(block)):
                        found.append(block)
            # A block that names the **day** the question is about is
            # the answer even when it carries none of the question's
            # distinctive words: "what do I need to study tomorrow?" is
            # answered by the block headed "Day 1: Sun 13 Dec", which
            # never says "study" or "tomorrow".  The day was resolved
            # before the search; a block that names a different day is
            # not an answer.
            if not found:
                day_when = the_date_named(the_day_in(prepared.question))
                if day_when:
                    for index, block in enumerate(blocks):
                        if names_this_day(block, day_when):
                            found.append(block)
                            # The heading is the first block and the
                            # day's content is the one after it: quote
                            # both, or the answer is a heading with
                            # nothing under it.
                            if index + 1 < len(blocks):
                                found.append(blocks[index + 1])
                            break
            return found

        # The document the question names, if it names one.  The name has
        # to say *all* of the question: "my lab exam routine" is a
        # reference to the document, while "when is my EEE311 lab exam"
        # is a question about one row of it.
        #
        # "All of it" is per word, not per synonym.  A Bangla word that
        # the glossary reads as "schedule, routine" is covered by the
        # name if the name says *either* of them -- otherwise a
        # document called "LAB Exam routine" would fail to answer
        # "আমার ল্যাব এক্সাম রুটিন" because the glossary had two
        # words for one idea and the name had one of them.
        wanted = set(content_tokens(prepared.question))
        by_document: dict[str, list[tuple[int, SearchHit]]] = {}
        for position, hit in supplied:
            by_document.setdefault(hit.chunk.doc_id, []).append((position, hit))

        # The student's own programme comes first.  A student uploads
        # their own schedule and somebody else's, and both answer "when
        # is my final exam" -- but only one of them is about the courses
        # on the register, and quoting the other one, even with the
        # warning, puts the wrong date in front of the student.
        candidates = self._rank_documents(
            by_document, list(prepared.register_codes or [])
        )

        # And the schedule the question names comes first of all.  The
        # university publishes two exam schedules for the same
        # programme -- the laboratory one and the written (theory) one
        # -- and a student who asks for the theory schedule is not
        # answered with the laboratory rows.  The corpus itself says
        # which is which: "LAB" is written into the header of the
        # laboratory schedule.
        #
        # The kind is decided from the question's own words and from the
        # document's own header, and a document of the other kind is
        # skipped rather than ranked lower: it is not a weaker answer,
        # it is the wrong schedule, and the date, the room and the
        # teacher in it are all the wrong ones.
        wanted_kind = getattr(prepared, "kind", "") or question_kind(
            prepared.question
        )
        if wanted_kind:
            kinds = getattr(self.retriever, "document_kinds", {}) or {}
            kept = []
            for entries in candidates:
                doc_id = entries[0][1].chunk.doc_id
                # Only a document that declares the *other* kind is
                # skipped.  A document that declares no kind -- every
                # document that is not an exam schedule -- is never
                # guessed at.
                if contradicts(kinds.get(doc_id), wanted_kind):
                    continue
                kept.append(entries)
            candidates = kept

        for entries in candidates:
            title = entries[0][1].chunk.title or ""
            section = entries[0][1].chunk.section or ""
            name_tokens = set(tokenize(f"{title} {section}"))
            if not _name_covers(name_tokens, wanted, groups):
                continue

            # The document is the answer: quote the passage with the
            # most in it, the rows that match first.
            best: tuple[int, int, SearchHit, list[str]] | None = None
            for position, hit in entries:
                blocks = blocks_of(hit)
                if not blocks:
                    continue
                if best is None or len(blocks) > best[0]:
                    best = (len(blocks), position, hit, blocks)
            if best is None:
                continue
            _, position, hit, blocks = best
            # The student's own rows come first.  The schedule holds a
            # row for every course in the programme, and the question
            # "theory final" is about the student's own exams -- but the
            # first rows of the document are somebody else's, and the
            # student was shown CSE209's date, room and teacher.
            if register:
                own = self._own_blocks(entries, register)
                if own:
                    hit = own[0][1]
                    position = own[0][0]
                    return hit, position, [block for _, _, block in own[:4]], True
            # **A question about the student's own values is answered from
            # their own rows only.**  Someone else's scanned marksheet is
            # a document too, and "my CGPA transcript" names it as well
            # as any routine is named -- but the CGPA written on it is
            # somebody else's.  Without the register there is no join
            # that says which rows are theirs, and when no block carries
            # the student's own id either, the document holds no row of
            # theirs at all -- so it is skipped rather than quoted, and
            # the refusal stands.
            if (
                prepared.personal_question
                and set(getattr(prepared, "topics", None) or [])
                & {"results", "attendance"}
                and not self._blocks_own(blocks[:4], entries, register)
            ):
                sid = str(getattr(prepared, "student_id", "") or "")
                if not sid or not any(
                    _names_the_student(block, sid) for block in blocks[:4]
                ):
                    continue
            # A question about a **day** is answered by that day's
            # block, not by the beginning of the document: quoting the
            # first days of a plan for a question about a later day
            # puts another day's work in front of the student as
            # though it were theirs.  And when the document has no
            # block for that day, there is no answer in it to quote --
            # the covered path below declines rather than guessing.
            named_day = the_date_named(the_day_in(prepared.question))
            if named_day:
                for day_position, day_hit in entries:
                    day_blocks = blocks_of(day_hit)
                    for day_index, day_block in enumerate(day_blocks):
                        if names_this_day(day_block, named_day):
                            quoted = [day_block]
                            if day_index + 1 < len(day_blocks):
                                quoted.append(day_blocks[day_index + 1])
                            return (
                                day_hit,
                                day_position,
                                quoted[:4],
                                self._blocks_own(quoted[:4], entries, register),
                            )
                continue
            # In document order: the question was the document, so the
            # beginning of it is the answer.
            return hit, position, blocks[:4], self._blocks_own(blocks[:4], entries, register)

        # Not a reference to a document: the row that carries the words.
        # The document has to hold the question first -- a row that
        # carries one word of it is not an answer to the question.
        named = course_codes_in(prepared.question)
        # The documents that hold the question.  A row that carries one
        # word of it is not an answer to it.
        # The document is judged by the date the question **means**.
        # "What do I need to study tomorrow?" is in no document -- the
        # timetable says "13 Dec" -- so the covered check is given the
        # question with the day word replaced by that date, which is
        # the same reading the gate was given before the search.  A
        # document that names that date holds the question.
        covered_tokens = tokens
        cover_day = the_date_named(the_day_in(prepared.question))
        if cover_day:
            covered_tokens = [
                token
                for token in content_tokens(
                    _day_words(cover_day)
                )
                if len(token) >= 3
            ] + [
                token
                for token in tokens
                if token not in ORDER_WORDS
                and token != the_day_in(prepared.question).word
            ]
        covered = [
            entries
            for entries in candidates
            if _document_covers(
                covered_tokens,
                entries,
                groups,
                threshold=self.settings.refuse_min_coverage,
            )
        ]
        # The student's own row comes first, in a marks sheet as much as
        # in a schedule.  A sheet holds a row for every student of the
        # class, and the register cannot say which of those rows is the
        # student's -- but the student's id can, because the sheet prints
        # it beside every row.
        #
        # It is looked for in **every** document that holds the question,
        # and not in one at a time.  Two copies of the same sheet are
        # often in the phone -- the teacher posts it, and posts it again
        # after a mark is filled in -- and the row of the first copy
        # stops before the mark while the row of the second one carries
        # it.  A row that stops early is the same row before it was
        # filled in, so it is left out.
        #
        # It is read only for a question about a mark: a question about
        # what the teacher said is answered by what the teacher said.
        if "results" in (getattr(prepared, "topics", None) or []):
            own_row = self._the_student_s_own_row(
                [
                    (position, hit)
                    for entries in covered
                    for position, hit in entries
                ],
                str(getattr(prepared, "student_id", "") or ""),
                code=named[0] if named else "",
            )
            if own_row is not None:
                position, hit, block = own_row
                return hit, position, [block], True
        for entries in covered:
            # A course in the question pins the row.  The student's own
            # row is the answer only when the question does not say
            # which course it is about: "when is my final exam" is
            # answered by their own row, and "when is my EEE311 lab
            # exam" is answered by EEE311's row, whether or not it is
            # theirs.
            if named:
                pinned = self._row_for_code(entries, named[0], register)
                if pinned is not None:
                    position, hit, block = pinned
                    # **A mark in a sheet is the student's or it answers
                    # nothing.**  "my marks CSE403" pins the row by the
                    # course -- and the sheet holds a row of that course
                    # for every student of the class.  When the question
                    # is about the student's own mark, the pinned row has
                    # to be theirs -- the register's join, or the id
                    # printed beside it -- and a classmate's row is
                    # skipped rather than quoted.
                    if (
                        prepared.personal_question
                        and "results" in (getattr(prepared, "topics", None) or [])
                        and not self._block_is_own(block, entries, register)
                    ):
                        sid = str(getattr(prepared, "student_id", "") or "")
                        if not sid or not _names_the_student(block, sid):
                            continue
                    return hit, position, [block], self._block_is_own(
                        block, entries, register
                    )
                continue
            # The student's own row in this document comes first.  A
            # schedule holds a row for every course in the programme,
            # and only one of them is this student's -- so the row that
            # is quoted has to be the one the register says is theirs.
            if register:
                own = self._own_row(entries, register)
                if own is not None:
                    position, hit, block = own
                    return hit, position, [block], True
            for position, hit in entries:
                matching = matches(blocks_of(hit))
                if matching:
                    # **A question about the student's own record (their
                    # CGPA, their attendance, their marks) can only be
                    # answered from their own row -- not from any
                    # document that happens to carry the question's
                    # words.  Someone else's scanned marksheet image
                    # with "CGPA 3.65" on it is not their CGPA; their
                    # classmate's attendance card is not their
                    # attendance.  When nobody is signed in, there is no
                    # student id to match against, so nothing in the
                    # corpus can be their row.
                    if prepared.personal_question:
                        own_row = self._the_student_s_own_row(
                            [(position, hit)],
                            str(getattr(prepared, "student_id", "") or ""),
                            code="",
                        )
                        if own_row is None:
                            continue
                        position, hit, block = own_row
                        return hit, position, [block], True
                    return hit, position, matching[:4], self._blocks_own(
                        matching[:4], entries, register
                    )

        return None

    def _following_chunk(self, hit: SearchHit) -> SearchHit | None:
        """The chunk that follows this one in the same document, if any.

        A document laid out by day is chunked heading-then-content:
        the heading chunk, then the chunk that holds that day's work,
        then the next heading.  So a hit that is only a heading --
        "Day 2: Mon 14 Dec" -- shows the model a heading with nothing
        under it, and the model answers with the heading.

        The following chunk is the next ordinal in the same document,
        taken from the index itself rather than from the hits: the
        content chunk may not have been retrieved at all, because the
        heading matched the question and the content did not.

        Only that one chunk is returned.  The one after it is the next
        day, and showing it would put another day's work in front of
        the student as this day's.
        """

        try:
            position = int(getattr(hit.chunk, "ordinal", 0))
        except (TypeError, ValueError):
            return None
        index = getattr(getattr(self.retriever, "index", None), "chunks", None)
        if not index:
            return None
        doc_id = hit.chunk.doc_id
        for candidate in index:
            if getattr(candidate, "doc_id", None) != doc_id:
                continue
            try:
                ordinal = int(getattr(candidate, "ordinal", -1))
            except (TypeError, ValueError):
                continue
            if ordinal == position + 1:
                return SearchHit(chunk=candidate)
        return None

    def _the_content_after(
        self, prepared: PreparedAnswer, hit: SearchHit, position: int
    ) -> list[tuple[str, str]]:
        """The chunks of the same document that follow the one that was quoted.

        A lead chunk that is a **label** names the thing and holds none of
        it.  The retriever puts the chunks that follow it in beside it, so
        they are the passages after it in the list, and each one is quoted
        with its own label.
        """

        if not _the_first_chunk(hit.chunk):
            return []
        out: list[tuple[str, str]] = []
        hits = list(prepared.hits)
        for index in range(position + 1, len(hits)):
            follower = hits[index]
            if follower.chunk.doc_id != hit.chunk.doc_id:
                # Another document's label can come between the label and
                # the content it names: two files that are nearly the
                # same score the same, so one label sits next to the
                # other's.  The content of the document that was quoted
                # is still in the list -- further down it -- so the walk
                # **skips** the other documents and keeps looking.
                continue
            label = f"S{index + 1}"
            for block in (follower.chunk.text or "").split("\n\n"):
                if block.strip():
                    out.append((block.strip(), label))
            if len(out) >= 6:
                break
        return out

    def _names_their_own_section(self, blocks: list[str], register: list[Any]) -> bool:
        """Does this text name the student's own run of the course?

        A row that says "CSE401-19" is the student's own row when the
        register says they are in CSE401, section 19.  The section is
        what makes a row theirs, and a row that carries it is not
        somebody else's.
        """

        text = " ".join(blocks).upper()
        if not text:
            return False
        for course in register:
            code = str(getattr(course, "code", "") or "").upper()
            section = str(getattr(course, "section", "") or "").strip()
            if not code or not section:
                continue
            for separator in ("-", "/"):
                if re.search(
                    rf"{re.escape(code)}\s*{re.escape(separator)}\s*"
                    rf"{re.escape(section)}\b",
                    text,
                ):
                    return True
            # "CSE401, section 19" and "CSE401 Section: 19" say it in
            # words rather than with a dash.
            if re.search(
                rf"{re.escape(code)}\b[^\w]{{0,12}}SECTION\D{{0,3}}"
                rf"{re.escape(section)}\b",
                text,
            ):
                return True
        return False

    def _holds_a_time_and_a_room(self, blocks: list[str]) -> bool:
        """Does this text hold a time and a room?

        The warning says "the time and the room in it are not yours",
        so it is only about a row that has a time and a room in it.
        A message from a class group has neither, and warning about
        the time and the room in it is warning about nothing.
        """

        text = " ".join(blocks)
        if not text:
            return False
        has_time = bool(re.search(r"\d{1,2}:\d{2}\s*(AM|PM)", text, re.I))
        has_room = bool(re.search(r"\bRoom\s*\d+", text, re.I))
        return has_time and has_room

    def _own_blocks(
        self,
        entries: list[tuple[int, SearchHit]],
        register: list[Any],
    ) -> list[tuple[int, SearchHit, str]]:
        """The rows of these passages that the register says are the student's.

        A schedule holds a row for every course in the programme, and the
        row that is this student's is the one whose course code is on the
        register.  The rows are worked out once, from the register, and
        not by asking the question of each row.
        """

        if not register:
            return []
        rows = mark_rows(
            rows_from_chunks([hit.chunk for _, hit in entries]), register
        )
        own_texts = {
            (row.text or "").strip()
            for row in rows
            if row.on_register and (row.text or "").strip()
        }
        if not own_texts:
            return []
        found: list[tuple[int, SearchHit, str]] = []
        for position, hit in entries:
            for block in (hit.chunk.text or "").split("\n\n"):
                key = block.strip()
                if key and key in own_texts:
                    found.append((position, hit, key))
        return found

    def _block_is_own(
        self,
        block: str,
        entries: list[tuple[int, SearchHit]],
        register: list[Any],
    ) -> bool:
        """Is this block the student's own row?"""

        if not register:
            return False
        rows = mark_rows(
            rows_from_chunks([hit.chunk for _, hit in entries]), register
        )
        for row in rows:
            if not row.on_register:
                continue
            text = (row.text or "").strip()
            if text and text in block:
                return True
        return False

    def _blocks_own(
        self,
        blocks: list[str],
        entries: list[tuple[int, SearchHit]],
        register: list[Any],
    ) -> bool:
        """Is any of these blocks the student's own row?"""

        return any(self._block_is_own(block, entries, register) for block in blocks)

    def _row_for_code(
        self,
        entries: list[tuple[int, SearchHit]],
        code: str,
        register: list[Any] | None = None,
    ) -> tuple[int, SearchHit, str] | None:
        """The row of a course, in this document.

        The course in the question is the course in the answer.  The
        row is found by the code itself, because a row carries its
        course code and its section and the two together are what makes
        a row somebody's or the student's.

        The student's **own run** of the course comes first.  A schedule
        holds the same course in several sections -- CSE437 in 17 and in
        19 -- and a student asking about their own exam is asking about
        their own section of it.  Without this the first row of the
        course in the document was quoted, which is somebody else's
        exam.
        """

        wanted = code.upper()
        if register:
            rows = mark_rows(
                rows_from_chunks([hit.chunk for _, hit in entries]), register
            )
            own = [
                row
                for row in rows
                if row.mine and wanted in (row.code or "").upper()
            ]
            if own:
                for position, hit in entries:
                    for block in (hit.chunk.text or "").split("\n\n"):
                        key = block.strip()
                        if not key:
                            continue
                        for row in own:
                            text = (row.text or "").strip()
                            if text and (text == key or text in key):
                                return position, hit, key
        for position, hit in entries:
            for block in (hit.chunk.text or "").split("\n\n"):
                key = block.strip()
                if key and wanted in key.upper():
                    return position, hit, key
        return None

    def _the_student_s_own_row(
        self,
        entries: list[tuple[int, SearchHit]],
        student_id: str,
        *,
        code: str = "",
    ) -> tuple[int, SearchHit, str] | None:
        """The row in these documents that is the student's own.

        A marks sheet holds a row for every student of the class, and
        the row that is this student's is the one that carries their
        id.  The register cannot say which row it is -- a register
        holds courses, not students -- but the id can: the sheet prints
        the id of every student, and the account's address is that id.

        **Two copies of the same sheet are often in the phone.**  The
        teacher posts it, and posts it again after a mark is filled in;
        the first copy's row stops before the mark and the second
        copy's row carries it.  So a row that is the **beginning** of
        another row is that row before it was filled in, and it is left
        out: the fuller row is the answer, and quoting the shorter one
        beside it would read as a second mark.

        The course the question names has to be in the row, when the
        question names one: the row of another course is not the
        answer to a question about this one, even when it is the
        student's own row.
        """

        if not student_id:
            return None
        wanted = code.upper().strip()
        found: list[tuple[int, SearchHit, str]] = []
        for position, hit in entries:
            for block in (hit.chunk.text or "").split("\n\n"):
                key = block.strip()
                if not key:
                    continue
                if wanted and wanted not in key.upper():
                    continue
                if not _names_the_student(key, student_id):
                    continue
                found.append((position, hit, key))
        if not found:
            return None
        # The row that stops early is the same row before it was filled
        # in, so it is left out.
        kept = [
            row
            for row in found
            if not any(
                other[2] != row[2] and other[2].startswith(row[2]) for other in found
            )
        ]
        if not kept:
            kept = found
        # The fullest row first: it is the one that was filled in.
        kept.sort(key=lambda row: len(row[2]), reverse=True)
        return kept[0]

    def _own_row(
        self,
        entries: list[tuple[int, SearchHit]],
        register: list[Any],
    ) -> tuple[int, SearchHit, str] | None:
        """The student's own row in this document, if it holds one.

        A student uploads their own programme's schedule and somebody
        else's, and asks "when is my final exam".  Both schedules hold
        rows that carry the word "exam", and the row that was quoted
        first is often somebody else's -- which puts the wrong time and
        the wrong room in front of the student, with a warning attached
        that does not make it right.

        So the join is made here, and it is the join the register
        holds: the row is the student's only when the **course and the
        section** match.
        """

        chunks = [hit.chunk for _, hit in entries]
        rows = mark_rows(rows_from_chunks(chunks), register)
        # The student's **own run** of the course first: the course *and*
        # the section.  A row of a course the student takes, in a section
        # that is somebody else's, is not their exam -- and the row that
        # was quoted first was often one of those: CSE437 section 17 was
        # quoted to a student whose CSE437 is section 19.
        mine = [row for row in rows if row.mine]
        if not mine:
            # No run of their own: the course is on the register, but the
            # schedule holds no row for their section of it.
            mine = [row for row in rows if row.on_register]
        if not mine:
            return None

        # The row has to be in a passage that was retrieved, so that the
        # citation points at something the student can open.
        for position, hit in entries:
            for block in (hit.chunk.text or "").split("\n\n"):
                key = block.strip()
                if not key:
                    continue
                for row in mine:
                    text = (row.text or "").strip()
                    if text and (text == key or text in key):
                        return position, hit, key
        return None

    #: The words a passage uses when it says that the record does **not**
    #: hold the answer.
    #:
    #: A passage that says this is the answer, not a failure to find
    #: one: the student is told which record and which page, and that is
    #: something they can act on -- connect the service, or ask the
    #: office that keeps it.  "I could not find that in your own record"
    #: says none of that, and the model reached for it every time: the
    #: passages in front of it said "your SIMS has no attendance page"
    #: and "Google Classroom is not connected", and it read them as a
    #: refusal rather than as the answer.
    RECORD_LACKS = (
        "could not be read",
        "is not connected",
        "no attendance page",
        "nothing was found there",
        "could not be read from it",
        "no message has arrived",
        "no group message has arrived",
    )

    #: The words that are the shape of a question rather than its
    #: subject.  "What is my exam syllabus" asks about an exam
    #: syllabus; "what" and "my" are how the question is shaped, and a
    #: passage that holds the word "what" holds nothing.  Counting them
    #: let a note that begins "What your record could not say" beat the
    #: passage that actually answered the question.
    QUESTION_WORDS = frozenset(
        {
            "what", "which", "when", "where", "who", "whom", "whose",
            "why", "how", "my", "mine", "me", "myself", "our", "ours",
            "you", "your", "yours", "please", "tell", "give", "show",
            "say", "know", "have", "has", "had", "was", "were", "are",
            "and", "the", "for", "with", "that", "this", "there",
            "from", "about", "been", "being", "does", "did", "can",
            "could", "will", "would", "should",
        }
    )

    def _is_a_gap_note(self, source: Any) -> bool:
        """Does this passage only say what the record does not hold?"""

        body = str(getattr(source, "text", "") or "").lower()
        if not body.strip():
            return False
        return any(marker in body for marker in self.RECORD_LACKS)

    def _asked_words(
        self,
        question: str,
        groups: dict[str, list[str]] | None = None,
    ) -> set[str]:
        """The words of a question that carry its **subject**.

        A Bangla question has no Latin words in it and the passages
        are in English, so the English words the question stands for
        are asked for as well: "আমার পরবর্তী পরীক্ষা কবে?" is about
        "exam" and "examination", and without them every comparison
        came out at zero -- the passage that held the answer looked
        like a passage that held nothing.
        """

        words: set[str] = set()
        for word in re.findall(r"[a-z0-9']+", (question or "").lower()):
            word = word.replace("'", "")
            if len(word) <= 2:
                continue
            if word in self.QUESTION_WORDS:
                continue
            stem = word[:-1] if word.endswith("s") else word
            if stem in self.QUESTION_WORDS:
                continue
            words.add(word)
        for english in (groups or {}).values():
            for raw in english:
                word = str(raw or "").strip().lower()
                if len(word) <= 2 or word in self.QUESTION_WORDS:
                    continue
                stem = word[:-1] if word.endswith("s") else word
                if stem in self.QUESTION_WORDS:
                    continue
                words.add(word)
        return words

    def _shared_words(self, source: Any, asked: set[str]) -> int:
        """How many of the asked words a passage holds."""

        body = str(getattr(source, "text") or "").lower()
        return sum(1 for word in asked if word in body)

    def _record_lacks_passage(self, prepared: PreparedAnswer) -> str:
        """The record's own "I do not hold it", as text.

        A passage that says what the record does not hold **is** the
        answer to the question: the student is told which record and
        which page, and can act on it -- connect the service, or ask the
        office that keeps it.
        """

        for source in list(getattr(prepared, "personal_sources", None) or []):
            body = str(getattr(source, "text", "") or "").strip()
            if not body:
                continue
            if not any(marker in body.lower() for marker in self.RECORD_LACKS):
                continue
            label = getattr(source, "label", "P1")
            title = getattr(source, "title", "") or "your record"
            return f"{title} [{label}]:\n\n{body[:1200]}"
        return ""

    def _excerpt(self, body: str, asked: set[str], limit: int = 1200) -> str:
        """The part of a passage that is about the question.

        A passage is not always short: the classroom holds every
        course, every assignment and every post, and the teacher's post
        about the exam syllabus sits in the middle of it.  The first
        thousand characters are the courses and the deadlines, and the
        answer is nowhere in them -- so the passage is cut around the
        words the question uses.

        The same window is shown to the model when it is asked which
        passage answers the question, so the model sees what the
        student will be shown.
        """

        text = str(body or "")
        if len(text) <= limit:
            return text
        words = asked or set()
        if not words:
            return text[:limit]
        step = max(200, limit // 4)
        last = max(0, len(text) - limit)
        # The last window matters as much as the first: the teacher's
        # post is often at the end of the classroom listing, and a
        # window that never reached the end would never find it.
        starts = list(range(0, last + 1, step))
        if last not in starts:
            starts.append(last)
        best_start = 0
        best_score = -1
        for start in starts:
            window = text[start:start + limit].lower()
            score = sum(window.count(word) for word in words)
            if score > best_score:
                best_score = score
                best_start = start
        if best_score <= 0:
            # Nothing in the passage speaks to the question, so the head
            # of it is what there is.
            return text[:limit]
        # The window is moved so that the words the question uses sit
        # near the front of it: the answer is in the middle of a
        # passage, and the student is shown the answer, not the list
        # that comes before it.
        window = text[best_start:best_start + limit].lower()
        anchor = min(
            (window.find(word) for word in words if window.find(word) >= 0),
            default=0,
        )
        start = best_start + max(0, anchor - limit // 4)
        # The window starts on a line, so a passage is not cut through
        # the middle of one.
        head = text.rfind("\n", 0, start)
        if head != -1:
            start = head + 1

        # The window alone is not the passage: the answer is often at
        # the **end** of it.  The passage that answers "when is my next
        # exam" is 5,400 characters of "these courses are NOT on the
        # student's register", and the student's own rows are at the
        # end of it -- while the question's own words ("exam") are in
        # the noise at the top.  So the head and the tail are shown
        # with it, and the answer is in one of the three.
        parts: list[str] = []
        if start > 0:
            beginning = text[:400].rstrip()
            if beginning:
                parts.append(beginning)
        parts.append(text[start:start + limit].rstrip())
        if start + limit < len(text):
            end = text[-700:].lstrip()
            if end:
                parts.append(end)
        return "\n...\n".join(parts)

    def _model_picks_the_passage(
        self, prepared: PreparedAnswer, sources: list[Any]
    ) -> Any | None:
        """Ask the model which passage answers the question.

        The word-overlap is a guess: it counts the words the question
        and the passage share, and a note that begins "What your record
        could not say" shared them with almost any question.  The model
        is the one that understands what a question is asking for, so
        it is asked -- "which of these passages answers the question?"
        -- and it answers with a label and nothing else.

        It is asked only when the model did not answer the question in
        the first place, so this is a second chance and not a second
        opinion, and it is asked only about the student's own record,
        which is the one place a passage can be quoted instead of an
        answer.
        """

        if not sources:
            return None
        question = str(getattr(prepared, "question", "") or "")
        asked = self._asked_words(question, getattr(prepared, "groups", None))
        blocks: list[str] = []
        for source in sources:
            body = str(getattr(source, "text", "") or "").strip()
            if not body:
                continue
            label = str(getattr(source, "label", "") or "")
            title = str(getattr(source, "title", "") or "your record")
            blocks.append(f"[{label}] {title}\n{self._excerpt(body, asked, 1500)}")
        if not blocks:
            return None
        prompt = (
            "These are passages from one student's own university record.\n\n"
            + "\n\n".join(blocks)
            + f"\n\nThe student's question: {question}\n\n"
            "Which passage above answers the question? Answer with that "
            "passage's label and nothing else -- for example 'P3'.\n"
            "A passage that says what the record does **not** hold is not "
            "the answer"
            + (f": {self._gap_labels(sources)}." if self._gap_labels(sources) else ".")
            + "\nIf none of them answers the question, answer 'none'."
        )
        try:
            result = self.provider.generate(
                prompt,
                system=(
                    "You match a question to the passage that answers it. "
                    "You answer with a label and nothing else."
                ),
                temperature=0.0,
                max_tokens=40,
            )
        except Exception:  # noqa: BLE001 - a model that cannot be asked cannot answer
            return None
        if not getattr(result, "ok", False):
            return None
        text = str(getattr(result, "text", "") or "").strip()
        match = re.search(r"\b(P\d{1,2})\b", text)
        if not match:
            return None
        label = match.group(1)
        for source in sources:
            if str(getattr(source, "label", "") or "") == label:
                return source
        return None

    def _record_lacks_fallback(self, prepared: PreparedAnswer) -> Answer | None:
        """The record's own "I do not hold it", quoted instead of a refusal."""

        sources = list(getattr(prepared, "personal_sources", None) or [])

        # A question that asks two things is answered by the passages of
        # **both** when the model does not answer it.  Quoting the first
        # passage answers one part and drops the other, and the student
        # is left with half an answer: "how much have I missed, and
        # show me my unread messages" came back with the record's gap
        # and nothing about the messages.
        if getattr(prepared, "multi_part", False) and len(sources) > 1:
            pieces: list[str] = []
            for source in sources:
                body = str(getattr(source, "text", "") or "").strip()
                if not body:
                    continue
                label = getattr(source, "label", "P1")
                title = getattr(source, "title", "") or "your record"
                pieces.append(f"{title} [{label}]:\n{body}")
            if pieces:
                return Answer(
                    question=prepared.question,
                    text="\n\n".join(pieces)[:4000],
                    refused=False,
                    refusal_reason="",
                    confidence=prepared.search.confidence,
                    sources=prepared.source_payloads,
                    retrieved_documents=prepared.retrieved_documents,
                    retrieved_texts=prepared.retrieved_texts,
                    retrieved_chunk_ids=prepared.retrieved_chunk_ids,
                    retrieval=prepared.search.to_dict(),
                    provider=self.provider.name,
                    model=getattr(self.provider, "model", ""),
                    backend_notes=[
                        "The model did not answer, so the passages that hold "
                        "the answer are quoted instead."
                    ],
                    follow_up=prepared.follow_up,
                    context_used=prepared.context_used,
                    personal=True,
                    personal_notes=prepared.personal_notes,
                    personal_question=prepared.personal_question,
                    signed_out=prepared.signed_out,
            web_remembered=prepared.web_remembered,
                )

        # **The model is asked which passage answers the question.**
        chosen = self._model_picks_the_passage(prepared, sources)
        if chosen is not None and not self._is_a_gap_note(chosen):
            return self._quoted_passage(
                prepared,
                chosen,
                "The model did not answer, so the passage it chose as the "
                "answer is quoted instead.",
            )

        # **A gap note is not an answer when the answer is right there.**
        #
        # "What is my exam syllabus" came back as the record's own "the
        # exam page of your SIMS could not be read" while the classroom
        # passage beside it held the teacher's own post about that very
        # syllabus.  A note about one page missing must not stand in for
        # another page that holds the answer -- so the two are compared,
        # and the one that holds more of the question's subject wins.
        gaps = [source for source in sources if self._is_a_gap_note(source)]
        content = [source for source in sources if not self._is_a_gap_note(source)]
        if content and gaps:
            asked = self._asked_words(
                getattr(prepared, "question", "") or "",
                getattr(prepared, "groups", None),
            )
            holding = self._closest_source(prepared, content)
            lacking = self._closest_source(prepared, gaps)
            if self._shared_words(holding, asked) > self._shared_words(lacking, asked):
                return self._quoted_passage(
                    prepared,
                    holding,
                    "The model did not answer, so the passage that holds the "
                    "answer is quoted instead.",
                )

        if content:
            # The model chose nothing and no passage is a gap note, and
            # the student was told "I could not find that in your own
            # record" while the passage that holds the answer was in
            # front of the model.  So the passage that holds the most
            # of the question's subject words is quoted instead.
            #
            # A question the record holds nothing about shares no
            # words with any passage, so the refusal still stands for
            # it.  And a messages passage is quoted only when it holds
            # at least **two** of the question's words: the passage
            # carries every group's newest message, so one shared word
            # -- "the" in a header, "message" in a title -- is a
            # coincidence, not a subject.
            asked = self._asked_words(
                getattr(prepared, "question", "") or "",
                getattr(prepared, "groups", None),
            )
            holding = self._closest_source(prepared, content)
            if holding is not None and not self._the_messages_do_not_answer(
                prepared, holding
            ):
                return self._quoted_passage(
                    prepared,
                    holding,
                    "The model did not answer, so the passage that holds the "
                    "answer is quoted instead.",
                )

        for source in gaps:
            return self._quoted_passage(
                prepared,
                source,
                "The model did not answer, so the record's own statement "
                "about what it does not hold is quoted instead.",
            )
        return None

    def _quoted_passage(self, prepared: PreparedAnswer, source: Any, warning: str) -> Answer:
        """One passage of the student's own record, quoted as the answer."""

        body = str(getattr(source, "text", "") or "").strip()
        label = getattr(source, "label", "P1")
        title = getattr(source, "title", "") or "your record"
        asked = self._asked_words(
            getattr(prepared, "question", "") or "",
            getattr(prepared, "groups", None),
        )
        # The passage often begins with the name of the thing it is a
        # passage of -- "Your WhatsApp messages" is a passage that opens
        # "Your WhatsApp messages (53 from your groups, ...)" -- and the
        # label beside it says the name already.  So the name is not
        # said twice.
        excerpt = self._excerpt(body, asked, 1200)
        if title and excerpt.startswith(title):
            excerpt = excerpt[len(title) :].lstrip(" :-:\n")
        return Answer(
            question=prepared.question,
            text=f"{title} [{label}]:\n\n{excerpt}",
            refused=False,
            refusal_reason="",
            confidence=prepared.search.confidence,
            sources=prepared.source_payloads,
            retrieved_documents=prepared.retrieved_documents,
            retrieved_texts=prepared.retrieved_texts,
            retrieved_chunk_ids=prepared.retrieved_chunk_ids,
            retrieval=prepared.search.to_dict(),
            provider=self.provider.name,
            model=getattr(self.provider, "model", ""),
            backend_notes=[warning],
            follow_up=prepared.follow_up,
            context_used=prepared.context_used,
            personal=True,
            personal_notes=prepared.personal_notes,
            personal_question=prepared.personal_question,
            signed_out=prepared.signed_out,
            web_remembered=prepared.web_remembered,
        )

    def _closest_source(self, prepared: PreparedAnswer, sources: list[Any]) -> Any:
        """The passage of the student's own record that is about the question.

        A fallback that quotes the wrong page is worse than no fallback:
        "your schedule says ..." is an answer to a question about the
        classroom, and the student cannot tell it from an answer.  So the
        passage is chosen by what it holds -- the one whose words are the
        question's words -- and the page that answers it is the one that
        is quoted.

        A question about a service is answered by the passage that holds
        the service's contents -- the messages, not the list of the
        groups they are in -- so that rule is kept as well.
        """

        question = str(getattr(prepared, "question", "") or "")
        words = {word for word in re.findall(r"[a-z0-9']+", question.lower()) if len(word) > 2}
        # A Bangla question has no Latin words in it, so every passage
        # scored the same and the first one won -- and then it shared
        # no word with the question.  The English words the question
        # stands for are counted as well.
        for english in (getattr(prepared, "groups", None) or {}).values():
            for raw in english:
                word = str(raw or "").strip().lower()
                if len(word) > 2:
                    words.add(word)
        best = None
        best_score = -1.0
        for candidate in sources:
            title = str(getattr(candidate, "title", "") or "").lower()
            body = str(getattr(candidate, "text") or "").lower()
            score = 0.0
            if words:
                shared = sum(1 for word in words if word in body)
                score += shared / float(len(words))
            if "message" in title:
                # The contents of a service, not the list of its shelves.
                score += 0.5
            if score > best_score:
                best_score = score
                best = candidate
        return best if best is not None else sources[0]

    def _the_messages_do_not_answer(self, prepared: PreparedAnswer, source: Any) -> bool:
        """Does the messages passage hold nothing the question asked for?

        The messages passage is the newest message of every group, so it
        carries a wall of text whether or not any of it is about the
        question.  A fallback that quotes it answers "what did they say
        in the group?" with the canteen's biryani price when the question
        was about the lab report -- an unrelated SMS standing in for an
        answer.

        The gate is the same rule the messages themselves are matched by:
        the passage is relevant only when it holds at least **two** of the
        question's content words.  Two words is a subject; one is a
        coincidence.  A passage that says the record holds nothing -- the
        "no message has arrived yet" note -- is relevant to any question
        about the messages, because it is the honest answer.
        """

        title = str(getattr(source, "title", "") or "").lower()
        if "message" not in title and "group" not in title and "file" not in title:
            # Not a messages passage: the gate is about the messages.
            return False
        # **A question about the contents of the student's own service
        # is answered by the service's contents.**  "What did they say
        # in the group?" holds two content words and the messages hold
        # neither of them, and a gate that counts words would refuse
        # the very question the passage exists to answer.  So the
        # service question passes the gate: the messages are the
        # answer, whether or not they repeat the question's words.
        if getattr(prepared, "service_question", False):
            return False
        body = str(getattr(source, "text", "") or "").lower()
        if "no message has arrived" in body or "none of them is from a group" in body:
            # The record's honest "I hold nothing yet" is itself the
            # answer to a question about the messages.
            return False
        asked = self._asked_words(
            str(getattr(prepared, "question", "") or ""),
            getattr(prepared, "groups", None),
        )
        if not asked:
            # A question with no content words cannot be judged by
            # words, so the passage is not thrown out on a rule it
            # cannot be measured against.
            return False
        # **The passage's own scaffolding is not the messages.**  The
        # header line and the "Message from ..." prefix carry words
        # like "message", "group" and "from" that every question about
        # the messages would share, and a gate that counts them lets
        # any question through on a coincidence.  So only what the
        # students actually wrote is counted: the lines after the
        # scaffolding, with the prefixes taken off.
        held = set()
        for line in body.splitlines():
            line = line.strip().lower()
            if not line or line.startswith(("your whatsapp", "what your phone")):
                continue
            # The "Message from ..." prefix is scaffolding, not what
            # the student wrote: it is taken off and the message that
            # follows it is kept.  Skipping the whole line threw the
            # message itself away with the prefix.
            if line.startswith("message from"):
                line = line[len("message from") :].lstrip()
            for word in re.findall(r"[a-z0-9']+", line):
                if len(word) > 2:
                    held.add(word)
        # **One word of four is a near miss, not an unrelated SMS.**
        # "Did they post the lab report?" holds four content words and
        # the messages hold "lab" and "report" -- the same subject, two
        # words of it.  A gate that refuses it sends the student to a
        # refusal that could have been avoided, and the messages
        # passage is the record's own page about exactly that subject.
        # So the gate keeps the house rule: two words is a subject,
        # one is a coincidence, and the passage is quoted when it holds
        # at least two.
        shared = sum(1 for word in asked if word in held)
        return shared < 2


    def _record_fallback(
        self, prepared: PreparedAnswer, error: str = "", note: str = ""
    ) -> Answer | None:
        """The student's own record, quoted, when the model could not answer.

        The free tier of the model runs out, and a backend failure is
        not the student's fault.  When their own record holds the
        answer, it is quoted instead of an empty screen: "your schedule
        says ..." is an answer, and a blank one is not.

        The record is quoted as it stands.  It is the student's own
        page, and a line of it is more use to them than a refusal.
        """

        sources = list(getattr(prepared, "personal_sources", None) or [])
        if not sources:
            return None
        source = self._closest_source(prepared, sources)
        # **A wall of messages is not an answer to a question they do
        # not answer.**  The messages passage carries every group's
        # messages -- the newest of each, whether or not any of them is
        # about what was asked -- so a fallback that quotes it answers
        # "what did they say in the group?" with the canteen's biryani
        # price when the question was about the lab report.  The gate:
        # the passage is quoted only when it holds at least two of the
        # question's words, the same rule the messages themselves are
        # matched by.  Two words is a subject; one is a coincidence.
        if self._the_messages_do_not_answer(prepared, source):
            source = next(
                (
                    candidate
                    for candidate in sources
                    if not self._the_messages_do_not_answer(prepared, candidate)
                ),
                None,
            )
            if source is None:
                return None
        body = str(getattr(source, "text", "") or "").strip()
        if not body:
            return None
        label = getattr(source, "label", "P1")
        title = getattr(source, "title", "") or "your record"
        asked = self._asked_words(
            getattr(prepared, "question", "") or "",
            getattr(prepared, "groups", None),
        )
        quoted = self._excerpt(body, asked, 1200)
        # The same rule as the other quotation: a passage that opens
        # with the name of the document does not have it said again.
        if title and quoted.startswith(title):
            quoted = quoted[len(title) :].lstrip(" :-:\n")
        return Answer(
            question=prepared.question,
            text=f"{title} [{label}]:\n\n{quoted}",
            refused=False,
            refusal_reason="",
            confidence=prepared.search.confidence,
            sources=prepared.source_payloads,
            retrieved_documents=prepared.retrieved_documents,
            retrieved_texts=prepared.retrieved_texts,
            retrieved_chunk_ids=prepared.retrieved_chunk_ids,
            retrieval=prepared.search.to_dict(),
            provider=self.provider.name,
            model=getattr(self.provider, "model", ""),
            backend_notes=[
                note
                or (
                    "The model backend failed, so your own record is quoted "
                    "instead of an answer written from it."
                )
            ]
            + ([f"The model backend failed: {error}"] if error else []),
            follow_up=prepared.follow_up,
            context_used=prepared.context_used,
            personal=True,
            personal_notes=prepared.personal_notes,
            personal_question=prepared.personal_question,
            signed_out=prepared.signed_out,
            web_remembered=prepared.web_remembered,
        )

    def _supplied_fallback(
        self, prepared: PreparedAnswer, warnings: list[str] | None = None
    ) -> Answer | None:
        """The student's own document, quoted, when the model declined on it.

        A document the student uploaded is their own material and they
        asked about it by name.  When the model reads the passage and
        still says the sources do not answer the question, the honest
        reply is not "I could not find that in the Presidency University
        documents I have" -- the document is in the student's own hands,
        it is in the index, and the row that answers the question is
        sitting in it.

        So the row is quoted instead, and the citation points at the
        document the student uploaded.  Nothing is inferred and nothing
        is paraphrased: the words in the answer are the words in the
        file, which is what makes it safe to answer with a document the
        model was not able to read.

        It fires only when all of these hold:

        * the passage is the student's own material, not an official
          document -- an official document that the model read and
          found wanting is the model's judgement, and it stands;
        * the passage carries the words of the question, so the row
          being quoted is about what was asked and not merely nearby.

        A question about the student's own record is not excluded.  The
        record is one source of the answer and an uploaded document is
        another: a student who uploaded their own exam routine and asks
        "when is my EEE311 lab exam?" is asking about their own record,
        and the routine answers it even when SIMS does not.  When
        neither the record nor the document says anything about the
        question, the record's own refusal stands.
        """

        if prepared.signed_out:
            return None

        # **A question about another institution is not answered with
        # this university's own documents.**  Quoting the student's
        # own CSE401 document at "how does the grading system work at
        # MIT" is a wrong answer that looks right.
        if getattr(prepared, "other_institution", False):
            return None

        found = self._supplied_passage(prepared)
        if found is None:
            return None

        hit, position, matched, own = found
        label = f"S{position + 1}"
        title = hit.chunk.title or "your document"
        blocks = [(block, label) for block in matched[:4]]
        # A label is not a passage.  "Final Exam Suggestion" names the
        # thing and holds none of it, and the list under it is the thing.
        # The retriever puts that content in beside the label, so it is
        # the passage that follows -- and each chunk is quoted with its
        # own label, so the citation points at the text the student is
        # shown.
        #
        # Except when the question is about a **day**: the passages
        # that follow are the next days of the document, and appending
        # them quotes another day's work as though it were this day's.
        # The day's own block already carries its heading and its
        # content, which is the whole answer.
        if not the_date_named(the_day_in(prepared.question)) and not the_numbered_day(
            prepared.question
        ):
            for block, follower_label in self._the_content_after(prepared, hit, position):
                if len(blocks) >= 10:
                    break
                blocks.append((block, follower_label))
        quoted = "\n\n".join(f"{block} [{block_label}]" for block, block_label in blocks)
        text = f'Your document "{title}" says [{label}]:\n\n{quoted}'
        # A row that is somebody else's has to say so.  The EEE lab
        # routine is not the routine of a CSE student, and a quoted time
        # and room without that warning reads as though it were their
        # own exam.
        #
        # The warning is about the **row**, not about the document: a
        # schedule holds a row for every course in the programme, so a
        # document that holds other people's rows can also hold the
        # student's own, and warning them about the document would warn
        # them about their own row too.  The register is what says
        # whose row it is; and where there is no register -- the
        # student is signed out, or SIMS is not connected -- the
        # document is the only thing that can be judged, and then the
        # warning is about the document.
        register = list(getattr(prepared, "register", None) or [])
        quoted_codes = [code.upper() for code in course_codes_in(" ".join(matched[:4]))]
        if register and not own:
            # The row may name the student's own run of the course:
            # "CSE401-19" is the student's own row when the register
            # says they are in CSE401, section 19.  A warning that says
            # "that row is another section of a course you do take" on
            # the student's own row is a warning about nothing.
            own = self._names_their_own_section(matched[:4], register)
        warn = (not own) if register else (title in (prepared.not_theirs or set()))
        if warn and register and not quoted_codes:
            # A block that names no course is a heading, not a row.  There
            # is nothing to warn about, because there is no row: the
            # warning "that row is not on your register" under a heading
            # reads as though the heading were somebody else's.
            warn = False
        if warn:
            codes = [
                str(code)
                for code in (getattr(prepared, "register_codes", None) or [])
                if str(code).strip()
            ]
            if register:
                # The row may name a course the student **does** take, in
                # a section that is not theirs.  That is a different fact
                # from "not on your register", and the difference is the
                # whole point: their own exam is somewhere else in the
                # same document.
                own_section = ""
                for course in register:
                    code = str(getattr(course, "code", "") or "").upper()
                    if code and code in quoted_codes:
                        own_section = str(getattr(course, "section", "") or "")
                        break
                if own_section and self._holds_a_time_and_a_room(matched[:4]):
                    note = (
                        "\n\nNote: that row is another section of a course you "
                        f"do take -- your register has section {own_section}. "
                        "So the time and the room in it are not yours."
                    )
                elif own_section:
                    # The row is a course the student takes, but it
                    # is not a row with a time and a room in it -- a
                    # message from a class group, a list of topics.
                    # There is no exam time in it to be warned about.
                    note = ""
                else:
                    note = "\n\nNote: that row is not on your register"
                    if codes:
                        note += " (your register lists " + ", ".join(codes) + ")"
                    note += ", so it is somebody else's row, not yours."
            else:
                note = (
                    f'\n\nNote: the courses in "{title}" are not on your '
                    "register"
                )
                if codes:
                    note += " (your register lists " + ", ".join(codes) + ")"
                note += ", so that row is not yours."
            text += note

        report = verify_citations(text, prepared.source_map)
        warnings = list(warnings or [])
        backend_notes = [
            "The model did not answer this question, so the passage "
            "from your own document is quoted instead."
        ]
        if report.invalid_labels:
            warnings.append(
                "The answer cited labels that were not among the sources: "
                + ", ".join(sorted(set(report.invalid_labels)))
            )

        return Answer(
            question=prepared.question,
            text=text,
            refused=False,
            refusal_reason="",
            citations=report,
            sources=prepared.source_payloads,
            retrieved_documents=prepared.retrieved_documents,
            retrieved_texts=prepared.retrieved_texts,
            retrieved_chunk_ids=prepared.retrieved_chunk_ids,
            confidence=prepared.search.confidence,
            provider="extractive",
            model="",
            retrieval=prepared.search.to_dict(),
            warnings=warnings,
            backend_notes=backend_notes,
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
        # The notes that are about the backend rather than about the
        # sources.  They are kept apart all the way through, so that
        # the interface can say "the model backend failed" instead of
        # "check the sources".
        backend_notes: list[str] = []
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
            #
            # But a document the student uploaded is not the model's to
            # lose: when the backend is unreachable and their own
            # document answers the question, the row is quoted rather
            # than the student being told that a quota ran out.
            fallback = self._supplied_fallback(prepared)
            if fallback is not None:
                fallback.backend_notes.append(f"The model backend failed: {error}")
                return fallback

            backend_notes.append(f"The model backend failed: {error}")

            # The backend failed, but the student's own record is right
            # there.  An empty answer tells the student nothing; their
            # own schedule, quoted, tells them what they asked for.
            quoted = self._record_fallback(prepared, error)
            if quoted is not None:
                return quoted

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
                backend_notes=backend_notes,
                follow_up=prepared.follow_up,
                context_used=prepared.context_used,
                personal=personal,
                personal_notes=notes,
            )

        text = (text or "").strip()

        #: What the model asked back instead of answering, when it did.
        counter_text = ""

        # --- gate 2: did the model itself decline? ---
        #
        # A question with two parts can be answered in one part and
        # declined in the other, and the answer that came back is both.
        # That is not a refusal: the student asked for both parts, and
        # the part that was answered is still an answer.  So the two
        # are separated first, and only what is left is judged a
        # refusal.
        partial = split_partial_refusal(text) if text else None
        caveat = ""
        if partial is not None:
            text, caveat = partial
            warnings.append(
                "The model answered part of the question and declined the "
                f"rest: {caveat[:200]}"
            )
            # The part the model declined may be a part the record **does**
            # answer.  "Your SIMS has no attendance page" is the answer to
            # "how much have I missed", and the model read that passage
            # and said it could not find the information -- and in the
            # words of the wrong record, the university's printed
            # documents, when it was the student's own.  So the passage
            # goes into the answer instead of the part being left out.
            if prepared.personal_question:
                passage = self._record_lacks_passage(prepared)
                if passage:
                    text = f"{text}\n\n{passage}".strip()
                    # The passage answers the part the model declined, so
                    # the model's own "I could not find that" would
                    # contradict it: the answer would say "your SIMS has
                    # no attendance page, so the classes you missed
                    # cannot be read from it" and then "I could not
                    # find that in your own record".  What the model
                    # said is kept in the warning.
                    caveat = ""

        # --- gate 3: did the model ask the student a question back? ---
        #
        # "Which batch do you mean -- Day, Weekend or Evening?" is a
        # reasonable question to ask a person and a poor answer to give a
        # student who has already said "the BSc in CSE programme".  The
        # passages in front of the model held the three batches; the
        # model asked which one it wanted and gave the student nothing.
        #
        # A counter-question is treated as a non-answer, the same way a
        # refusal is, so that the paths which answer a question the
        # model did not answer are the paths that answer it: the
        # student's own document quoted, the record's note, and the
        # second attempt with the passages pointed at.
        if text and counter.is_counter_question(text):
            counter_text = text
            warnings.append(counter.counter_note(text))
            text = ""

        if not text or _looks_like_refusal(text):
            # A document the student handed us is quoted instead of
            # refused.  See :meth:`_supplied_fallback` for why.
            fallback = self._supplied_fallback(prepared, warnings)
            if fallback is not None:
                return fallback

            bangla = self._answer_in_bangla(prepared)
            if prepared.signed_out:
                decline = (
                    BANGLA_SIGNED_OUT_REFUSAL_TEXT if bangla else SIGNED_OUT_REFUSAL_TEXT
                )
            elif prepared.personal_question:
                # The record says what it does not hold, and that is the
                # answer: the student is told which record and which
                # page, and can act on it.  The model read the same
                # passage and refused it; the passage is quoted instead.
                lacks = self._record_lacks_fallback(prepared)
                if lacks is not None:
                    return lacks
                # A question about the contents of one of the student's
                # own services -- their WhatsApp, their Classroom -- is
                # answered by that service and by nothing else.  So when
                # the model declines a question about the messages in
                # the student's own groups, the messages are quoted: the
                # refusal said "I could not find that in your own
                # record" about a record that was in front of it.
                if prepared.service_question:
                    service = self._record_fallback(
                        prepared,
                        note=(
                            "The model asked a question back instead of "
                            "answering, so the messages of your own service are "
                            "quoted instead."
                        ),
                    )
                    if service is not None:
                        return service
                # The model declines in the words of the source it was
                # given, and when that source is the student's own record
                # it says "the documents" -- which is the wrong thing to
                # tell a student whose own SIMS page is missing
                # something.  The refusal is written for the personal
                # case, and what the model said is kept as a warning so
                # nothing is thrown away.
                if text:
                    warnings.append(
                        "The model reported that the sources did not answer "
                        f"the question: {text[:200]}"
                    )
                decline = self._personal_refusal_text(prepared, bangla)
            else:
                # The model's own decline is kept when it is in the
                # language of the question: it is the answer it gave, and
                # it is often more specific than the template ("contact
                # the Admission Office or Accounts Office regarding exam
                # fees").  But a model that declines a *Bangla* question
                # in English has answered a student who cannot read the
                # answer, so in that case the Bangla template is used and
                # what the model said is kept as a warning so nothing is
                # thrown away.
                #
                # When the web was searched and did not have the answer
                # either, the corpus refusal is the wrong text: it says
                # the question was not in "the Presidency University
                # documents" when the web was searched too, and it sends
                # the student to the Admissions Office for a question
                # about the weather.
                if prepared.web_sources:
                    # The model declined, and what it said was the corpus
                    # refusal -- "I could not find that in the Presidency
                    # University documents I have.  Please contact the
                    # Admissions Office" -- for a question about the
                    # weather.  That text is wrong twice over when the
                    # web was searched: the web was searched, and the
                    # Admissions Office does not own the weather.
                    if text:
                        warnings.append(
                            "The model declined with the corpus's words even "
                            f"though the web was searched: {text[:200]}"
                        )
                    decline = WEB_REFUSAL_TEXT
                elif text and bangla and not bilingual.is_bangla_question(text):
                    warnings.append(
                        "The model declined in English a question that was "
                        f"asked in Bangla: {text[:200]}"
                    )
                    text = ""
                    decline = BANGLA_REFUSAL_TEXT
                else:
                    decline = (BANGLA_REFUSAL_TEXT if bangla else REFUSAL_TEXT) if not text else text
            if counter_text:
                # The model asked the student a question back.  The
                # refusal for that is not the corpus's: nothing was
                # missing, and the honest thing to say is that the
                # answer was going to be a question.
                decline = COUNTER_REFUSAL_TEXT
            return Answer(
                question=prepared.question,
                text=decline,
                refused=True,
                refusal_reason=(
                    "the model asked a question back instead of answering"
                    if counter_text
                    else "the model reported that the sources did not answer the question"
                ),
                confidence=confidence,
                # Rule 229 for this path too: the model's own decline is
                # not evidence for anything, and a "could not find it"
                # that arrives with a source list under it reads as
                # though the sources were the answer.
                sources=[],
                retrieved_documents=prepared.retrieved_documents,
                retrieved_texts=prepared.retrieved_texts,
                retrieved_chunk_ids=prepared.retrieved_chunk_ids,
                retrieval=prepared.search.to_dict(),
                provider=provider,
                model=model,
                warnings=warnings,
                backend_notes=backend_notes,
                follow_up=prepared.follow_up,
                context_used=prepared.context_used,
                personal=personal,
                personal_notes=notes,
                personal_question=prepared.personal_question,
                signed_out=prepared.signed_out,
            web_remembered=prepared.web_remembered,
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

        # The same honesty about a cut, for a table: an answer that
        # stopped inside a row -- the model ran out of tokens mid-row,
        # or the cut above fell inside one -- ends on a row with its
        # last cells missing, and the student reads a figure out of the
        # wrong column and never knows.  The half-written row is
        # removed, and the removal is reported.
        text, incomplete_row = _trim_incomplete_table(text)
        if incomplete_row:
            warnings.append(
                "The answer was cut off inside a table; the half-written "
                "last row was removed."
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

        # The answer, and then the notes that belong with it.  The note
        # about a page that was read before goes **after** the answer:
        # what the model wrote is what the student reads first.
        carried = self._carry_the_note(text, prepared)
        remembered = self._remembered_note(prepared)
        if remembered:
            carried = f"{carried}\n\n{remembered}"

        return Answer(
            question=prepared.question,
            text=self._with_caveat(carried, caveat, prepared),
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
            backend_notes=backend_notes,
            follow_up=prepared.follow_up,
            context_used=prepared.context_used,
            personal=personal,
            personal_notes=notes,
            personal_question=prepared.personal_question,
            signed_out=prepared.signed_out,
            web_remembered=prepared.web_remembered,
        )

    # -- convenience ----------------------------------------------------
    def _rescue_is_worthwhile(self, prepared: PreparedAnswer, answer: Answer) -> bool:
        """Is it worth asking the model a second time?

        Only when the **corpus** opened the gate and the model declined
        anyway.  Three conditions, all of them necessary:

        * the gate opened on the corpus -- otherwise there is nothing to
          be rescued from, and the refusal was the right one;
        * there is a corpus passage in front of the model -- a refusal
          with only the student's own record in front of it is the
          record's own refusal, and the model cannot see more;
        * the model said something -- an empty answer is a backend
          failure, and that is handled where it happened, not here.
        """

        # **The student's own record is rescued too.**  It was not,
        # and that is where "what is my exam syllabus" died: the model
        # said it could not find the syllabus, the classroom passage
        # beside it held the teacher's own post about that very
        # syllabus, and the model was never asked again.
        #
        # It is rescued only when a passage holds **something**.  A
        # question whose passages are all notes about what is missing
        # has nothing to rescue, and the honest refusal is the right
        # one.
        if prepared.personal_sufficient and prepared.personal_sources:
            if not any(
                not self._is_a_gap_note(source)
                for source in prepared.personal_sources
            ):
                return False
            return not answer.error
        if not prepared.search.sufficient:
            return False
        if not any(
            str(payload.get("authority", "")).lower() in OFFICIAL_AUTHORITIES
            or str(payload.get("authority", "")).lower() in SUPPLIED_AUTHORITIES
            for payload in prepared.source_payloads
        ):
            return False
        if answer.error:
            return False
        return True

    def _gap_labels(self, sources: list[Any]) -> str:
        """The labels of the passages that only say what is missing."""

        return ", ".join(
            f"[{label}]"
            for label in (
                str(getattr(source, "label", "") or "")
                for source in sources
                if self._is_a_gap_note(source)
            )
            if label
        )

    def _gap_note(self, sources: list[Any]) -> str:
        """The note that names the gap-note passages, by their labels.

        "One of these passages is a note" leaves the model to work out
        which one; "P4 is a note" does not.  The model read the gap
        note and answered the student with it -- "what is my exam
        syllabus" came back as "the exam page of your SIMS could not be
        read" -- while the classroom passage beside it held the
        teacher's own post about that very syllabus.
        """

        labels = self._gap_labels(sources)
        if not labels:
            return ""
        return RESCUE_RECORD_NOTE.format(labels=labels)

    def _rescue(
        self, prepared: PreparedAnswer, answer: Answer, started: float
    ) -> Answer:
        """Ask the model again, with the passages pointed at.

        The second prompt is the first one plus a paragraph that says
        what the passages are and how to use them.  It changes nothing
        else: the same passages, the same question, the same rules --
        and if the model declines again, the refusal stands.
        """

        # The question's own words, named.  "What are the library
        # hours?" was refused with "Access thousands of books,
        # journals and digital resources 24/7" in front of it, because
        # the model was looking for the word "hours" and the passage
        # says "24/7".  Naming the terms tells it what the question is
        # about, so it can recognise them in another form.
        terms = [
            token
            for token in content_tokens(prepared.question)
            if len(token) > 2
            and token not in QUESTION_VERBS
            and token not in ORDER_WORDS
        ]
        named = ""
        if terms:
            named = (
                "\nThe question is about: "
                + ", ".join(dict.fromkeys(terms))
                + ". A passage that speaks to those words is the answer, "
                "even where it says it in another form."
            )

        extra = RESCUE_INSTRUCTION + named
        if prepared.personal_sources:
            note = self._gap_note(prepared.personal_sources)
            if note:
                extra += note

        result = self.provider.generate(
            prepared.prompt + extra,
            system=self._system_prompt(prepared),
            temperature=self.settings.llm_temperature,
            max_tokens=self.settings.llm_max_tokens,
        )
        if not result.ok:
            answer.backend_notes.append(
                "The model was asked a second time and the backend failed: "
                f"{result.error}"
            )
            return answer

        retried = self._finish(
            prepared,
            text=result.text,
            ok=True,
            provider=result.provider,
            model=result.model,
            error=result.error,
        )
        if retried.refused:
            answer.warnings.append(
                "The model was asked a second time and declined again."
            )
            return answer

        retried.warnings.append(
            "The model declined the first time even though the passages "
            "cover the question; it was asked again and answered from the "
            "same passages."
        )
        return retried

    def _remembered_note(self, prepared: PreparedAnswer) -> str:
        """The note that says the page was read before.

        A page that was fetched last week and a page that was fetched this
        morning are not the same page, and the student is the one who has
        to know which one they are reading.  The address is with the
        source, so the page can be read again.
        """

        if not getattr(prepared, "web_remembered", False):
            return ""
        return (
            "This answer comes from a page I looked up before, and the "
            "address is with the source.  The page may have changed since I "
            "read it."
        )

    def _with_caveat(
        self, text: str, caveat: str, prepared: PreparedAnswer
    ) -> str:
        """The answer, and the part that could not be answered.

        The caveat is what the model said it could not find, kept in
        its own words -- except when the question was about the
        student's own record, where "the Presidency University documents
        I have" is the wrong thing to say: what is missing is a page
        of *their* SIMS record, and the note under the answer says
        which page and why.
        """

        if not caveat:
            return text
        if prepared.personal_question:
            caveat = (
                "I could not find that in your own record -- "
                + caveat.rstrip(".") + "."
            )
        return f"{text}\n\n{caveat}"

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
