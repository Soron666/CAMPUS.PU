"""Conversation state: what the student asked before, and what that means now.

A student who has just asked about the CSE credit distribution and then
types "what about the fees?" means "the fees for the CSE programme".  An
assistant that cannot hold that thread is not a chat assistant, it is a
search box with good manners.

CAMPUS.PU has to hold that thread **without weakening the thing that
makes it worth having**.  It must still refuse when the corpus is silent
about the subject, and it must still cite.  So the conversation is used
in two separate places, doing two different jobs:

* **The prompt carries the conversation.**  The model reads the previous
  turns, so "that" and "it" have a referent.  This is what makes the
  *wording* of the answer correct.

* **The retrieval may be widened, but only as a rescue.**  When the
  student's question on its own does not retrieve enough evidence, the
  subject of the previous question is added to the *retrieval* query --
  never to the *gate*.  The gate still judges the question the student
  actually asked, so widening the search cannot make the assistant more
  willing to answer something the corpus does not cover.

The second mechanism is deliberately a rescue and not a rewrite.  If the
question on its own retrieves enough evidence, the conversation is not
used for retrieval at all.  That is what keeps every ordinary question
exactly as it was measured: the benchmark asks one question at a time,
and one-question-at-a-time behaviour is unchanged.

An earlier draft rewrote *every* question with the conversation attached.
It was abandoned: a question like "Is the library open on Sundays?" was
quietly becoming a question about whatever had been discussed before it,
and the only thing standing between that and a wrong answer was the
refusal threshold.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Iterable

import re

from .textproc import content_tokens, tokenize

#: Words that point back at something already mentioned.  Matched on the
#: *surface* form, because the stop-word list throws these away and the
#: deictic ones are exactly the ones worth keeping.
DEICTIC_WORDS = frozenset(
    """
    it its that this those these they them their he she him her his
    same mentioned above earlier previous latter former
    """.split()
)

#: Openers that mark a turn as continuing the previous one.
FOLLOW_UP_OPENERS = (
    "what about",
    "how about",
    "and about",
    "and what",
    "and how",
    "what else",
    "and also",
    "tell me more",
    "more about",
    "more on",
    "and then",
    "so what",
    "now what",
    "for that",
    "in that case",
)


@dataclass
class Turn:
    """One question and the answer that came back."""

    question: str
    answer: str = ""
    refused: bool = False
    sources: list[dict[str, Any]] = field(default_factory=list)
    created_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat(timespec="seconds")
    )
    question_at: str = ""
    answer_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "question": self.question,
            "answer": self.answer,
            "refused": self.refused,
            "sources": self.sources,
            "created_at": self.created_at,
            "question_at": self.question_at,
            "answer_at": self.answer_at,
        }

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "Turn":
        created_at = str(payload.get("created_at") or "")
        answer_at = str(payload.get("answer_at") or created_at)
        return cls(
            question=str(payload.get("question", "")),
            answer=str(payload.get("answer", "")),
            refused=bool(payload.get("refused", False)),
            sources=list(payload.get("sources") or []),
            created_at=created_at or answer_at,
            question_at=str(payload.get("question_at") or ""),
            answer_at=answer_at,
        )


#: The words that say the last answer was not what the student
#: wanted.  These are enough on their own: a student who says "this
#: is wrong" is correcting the last answer, whatever it was.
_COMPLAINT = re.compile(
    r"\b(wrong|incorrect|incorrectly|mistake|mistaken|misread)\b"
    r"|\bnot\s+(right|correct)\b",
    re.IGNORECASE,
)

#: The denials that say a thing is not what it was called.
_DENIAL = re.compile(r"\b(?:not|no|never|n't)\s+(\w+)", re.IGNORECASE)


#: The course and the section as a student states them in a correction:
#: "i am section 19 403", "I am in 403 section 19", "CSE403 section 17".
#: The course may be written with its letters or with its number alone,
#: and the number is three digits -- which is what a course code ends in.
_COURSE_NUMBER = re.compile(r"\b(?:[A-Za-z]{2,4})?(\d{3})\b")

#: The section, as the student writes it: "section 19", "sec. 17".
_SECTION_NUMBER = re.compile(r"\b(?:section|sec)\.?\s*(\d{1,3})\b", re.IGNORECASE)

#: The course and the section as **the answer** gave them: "CSE403,
#: section 17".  The answer is written by this system, so it says the
#: course and the section together, and a correction is read against it.
_ANSWER_PAIR = re.compile(
    r"\b[A-Za-z]{2,4}(\d{3})\b[^\n]{0,60}?\bsection[.:]?\s*(\d{1,3})\b",
    re.IGNORECASE,
)


def _disputes_a_section(question: str, previous_answer: str) -> bool:
    """Is the student giving a course and a section the answer did not?

    "i am section 19 403" is the student saying that the answer they
    were just given named the wrong section of the course.  It carries
    no word of complaint -- there is no "wrong" in it -- and it was
    refused with "I could not find that in the Presidency University
    documents I have", which is the one answer that helps nobody.

    So the shape is read on its own: a course and a section, and the
    answer gave that course a different section.
    """

    text = (question or "").strip()
    if not text or "?" in text:
        return False
    said = _SECTION_NUMBER.search(text)
    if not said:
        return False
    answered = _ANSWER_PAIR.findall(previous_answer or "")
    if not answered:
        return False
    named = {number for number, _ in answered}
    spoken = set(_COURSE_NUMBER.findall(text))
    if not (spoken & named):
        return False
    for number, section in answered:
        if number in spoken and section != said.group(1):
            return True
    return False


def is_correction(
    question: str,
    previous_question: str = "",
    previous_answer: str = "",
) -> bool:
    """Is this the student saying that the last answer was wrong?

    "this are lectures not assignment" is not a question about the
    university: it is the student saying that the list they were given
    is the wrong list.  It was refused with "I could not find that in
    the Presidency University documents I have", which is the one
    answer that helps nobody.

    It is recognised in two ways.  A complaint ("this is wrong") is a
    correction on its own -- the student is correcting whatever came
    last.  And a denial ("not assignments") is a correction when it
    denies a word the last answer used.

    It is deliberately narrow.  "I do not have assignment 1" denies a
    word the last answer used, but it denies "have", which the last
    answer did not say: that is a new question, and it is answered as
    one.  And a question is never a correction -- "is my cgpa wrong?"
    is a question.
    """

    text = (question or "").strip()
    if not text or "?" in text:
        return False
    if len(text.split()) > 16:
        return False
    if _COMPLAINT.search(text):
        return True
    if _disputes_a_section(text, previous_answer):
        return True
    words = set(content_tokens(text))
    if not words:
        return False
    earlier = set(content_tokens(f"{previous_question} {previous_answer}"))
    if not earlier:
        return False
    if not (words & earlier):
        return False
    for match in _DENIAL.finditer(text):
        denied = set(content_tokens(match.group(1)))
        if denied & earlier:
            return True
    return False


def is_follow_up(question: str, *, has_history: bool = True) -> bool:
    """Does this question continue the previous one?

    The test is deliberately conservative in one direction and permissive
    in the other.  Being wrong here is cheap: a false positive only
    triggers a second retrieval, and that retrieval still has to pass the
    gate on the student's own words.  A false *negative* costs a
    conversation that stops making sense, which is the thing the student
    notices.
    """

    if not has_history:
        return False

    text = (question or "").strip().lower()
    if not text:
        return False

    if any(text.startswith(opener) for opener in FOLLOW_UP_OPENERS):
        return True

    surface = set(tokenize(text, stem_words=False, drop_stopwords=False))
    if surface & DEICTIC_WORDS:
        return True

    # Nothing but function words -- "and that?", "why?", "how much?".
    if not content_tokens(text):
        return True

    return False


class Conversation:
    """The turns of one conversation, and what they imply for the next one."""

    def __init__(self, max_turns: int = 20) -> None:
        self.max_turns = max_turns
        self.turns: list[Turn] = []

    # -- state ----------------------------------------------------------
    def add(
        self,
        question: str,
        answer: str = "",
        refused: bool = False,
        sources: list[dict[str, Any]] | None = None,
        question_at: str | None = None,
        answer_at: str | None = None,
    ) -> Turn:
        answered_at = answer_at or datetime.now(timezone.utc).isoformat(timespec="seconds")
        turn = Turn(
            question=(question or "").strip(),
            answer=(answer or "").strip(),
            refused=bool(refused),
            sources=list(sources or []),
            created_at=answered_at,
            question_at=question_at or answered_at,
            answer_at=answered_at,
        )
        self.turns.append(turn)
        if len(self.turns) > self.max_turns:
            del self.turns[: len(self.turns) - self.max_turns]
        return turn

    def clear(self) -> None:
        self.turns.clear()

    @property
    def has_history(self) -> bool:
        return bool(self.turns)

    def recent(self, count: int = 4) -> list[Turn]:
        return self.turns[-count:]

    # -- context --------------------------------------------------------
    def context_terms(self, max_terms: int = 10) -> list[str]:
        """The subject words to widen a retrieval query with.

        The subject is the most recent question that was substantive
        enough to have one.  A follow-up like "what about the fees?" has
        a single content word, and treating *that* as the subject would
        throw away the thing the student is actually following up on.
        """

        source = ""
        for turn in reversed(self.turns):
            if len(content_tokens(turn.question)) >= 2:
                source = turn.question
                break
        if not source and self.turns:
            source = self.turns[-1].question

        terms: list[str] = []
        for token in content_tokens(source):
            if token not in terms:
                terms.append(token)
        return terms[:max_terms]

    def prompt_block(self, max_turns: int = 4, max_answer_chars: int = 400) -> str:
        """The conversation, formatted for the prompt.

        Returns an empty string when there is nothing to say, so the
        caller can pass it straight through without changing the prompt
        for a first question.
        """

        if not self.turns:
            return ""

        lines: list[str] = []
        for turn in self.turns[-max_turns:]:
            question = turn.question.strip()
            if not question:
                continue
            lines.append(f"student: {question}")
            answer = turn.answer.strip()
            if answer:
                if len(answer) > max_answer_chars:
                    answer = answer[: max_answer_chars - 1].rstrip() + "…"
                lines.append(f"assistant: {answer}")

        if not lines:
            return ""

        return "CONVERSATION SO FAR:\n" + "\n".join(lines) + "\nEND CONVERSATION"

    def to_dict(self) -> dict[str, Any]:
        return {"turns": [turn.to_dict() for turn in self.turns]}

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "Conversation":
        conversation = cls()
        for entry in payload.get("turns") or []:
            conversation.turns.append(Turn.from_dict(entry))
        return conversation


class ConversationStore:
    """Conversations, keyed by session id, held in memory only.

    In memory on purpose.  A student's questions about their own
    university are not something to write to disk by default, the
    service is bound to 127.0.0.1, and a server that forgets everything
    when it stops is a server that cannot leak anything either.
    """

    def __init__(self, max_sessions: int = 64) -> None:
        self.max_sessions = max_sessions
        self._sessions: dict[str, Conversation] = {}
        self._order: list[str] = []

    def get(self, session_id: str) -> Conversation:
        key = (session_id or "").strip() or "default"
        conversation = self._sessions.get(key)
        if conversation is None:
            conversation = Conversation()
            self._sessions[key] = conversation
            self._order.append(key)
            while len(self._order) > self.max_sessions:
                oldest = self._order.pop(0)
                self._sessions.pop(oldest, None)
        return conversation

    def holds(self, session_id: str, conversation: Conversation) -> bool:
        """Is this conversation still the one under this key?

        A chat that was deleted while its answer was being written is
        not written back.  The student asked for it to go, and the
        answer that was on its way put it in the list again -- so the
        answer is looked up, and the conversation that is under the key
        is compared with the one the turn belongs to.
        """

        key = (session_id or "").strip() or "default"
        return self._sessions.get(key) is conversation

    def reset(self, session_id: str) -> None:
        key = (session_id or "").strip() or "default"
        self._sessions.pop(key, None)
        if key in self._order:
            self._order.remove(key)

    def put(self, session_id: str, conversation: Conversation) -> Conversation:
        """Put a conversation back under its key.

        A conversation that was read back from the account database has
        to be given back to the store, or the next question would start
        an empty thread and the turn before it would be forgotten.  The
        key is touched so that the order still reflects when the student
        last used it.
        """

        key = (session_id or "").strip() or "default"
        self._sessions[key] = conversation
        if key in self._order:
            self._order.remove(key)
        self._order.append(key)
        while len(self._order) > self.max_sessions:
            oldest = self._order.pop(0)
            self._sessions.pop(oldest, None)
        return conversation

    def session_ids(self) -> list[str]:
        return list(self._order)
