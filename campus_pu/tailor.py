"""What the student would usefully ask next, written by the model.

The student writes a line, and beside the box the page offers what they
might have meant.  Those offers used to be matched by rules: the line
was compared with the words of a command, and the closest one was
offered.  That could not tell the difference between "what is due" --
which for this student means three assignments waiting in CSE437 -- and
a generic "Assignments" chip.

So the model writes them now.  It is given the student's own record --
their courses, the work that is waiting, their groups, what has just
arrived -- and the line they wrote, and it writes questions that are
specific to *this* student and to right now.

Two things do not change:

* the student still sees **their own words**.  The recommendation says
  the line back, so the offer is recognisably about their ask and not
  about somebody else's.  The tailoring is behind the suggestion; the
  text on the screen is the line they wrote.
* when there is no model, or the model's answer cannot be read, the
  rules answer as they did before.  A suggestion is a nicety, and a
  nicety that fails must not take the answer with it.
"""

from __future__ import annotations

import re
import threading
import time
from dataclasses import dataclass, field
from typing import Any

from .commands import is_assignment, is_given, is_turned_in

#: The words the model is given.  It is told the shape of the answer
#: and nothing else: the facts are the student's own record, and the
#: record is in the prompt beside them.
SYSTEM = """You are CAMPUS.PU, the assistant for a student of the Department of Computer Science and Engineering, Presidency University, Bangladesh.

You write the questions a student would usefully ask next.  You are given the line the student wrote and what is true about this student right now -- their courses, the work that is waiting for them, their groups, what has just arrived.

Write questions that are specific to THIS student and to right now: the course they are taking, the assignment that is waiting, the group that has said something.  Never a question you could ask of any student.

Rules:
1. The question you write must answer the line the student wrote -- the same thing, asked in a way the assistant can answer better.  Never offer a question about something else.
2. If one of the commands answers the line, offer that command's question, in the student's own words.
3. Write each question the way the student would type it.
4. Never invent a course code, a date, a mark, a teacher or a group.  Use only what the record gives you.
5. Give at most three questions, and no two that ask for the same thing.
6. Answer in the format below and nothing else.

Format:
1. <a short label> | <the question to ask> | <why this is worth asking now>
2. <a short label> | <the question to ask> | <why this is worth asking now>"""

#: How long the model is given to answer, and how long an answer is
#: kept.  The strip above the composer has to appear while the student
#: is still reading, and the chips under the box have to be there when
#: the page is drawn.
TIMEOUT_SECONDS = 6.0
CACHE_SECONDS = 600.0
CACHE_LIMIT = 60

#: The strip above the composer is asked while the student is typing,
#: so it is given less time and it is only asked about a line that
#: could be a question.  A fragment of a word is not a question to be
#: tailored, and the rules answer that one for free.
LIVE_TIMEOUT_SECONDS = 4.0
LIVE_MINIMUM = 10

#: The answers are kept for a while, so that the same line typed twice
#: is not asked of the model twice.
_CACHE: dict[str, tuple[float, list["Offer"]]] = {}
_LOCK = threading.Lock()


@dataclass
class Offer:
    """One thing the student might usefully ask next."""

    title: str
    question: str
    why: str = ""

    def to_dict(self) -> dict[str, Any]:
        """The shape the page reads."""

        return {
            "name": "",
            "title": self.title,
            "button": self.title,
            "phrase": self.question,
            "score": 1.0,
            "reason": self.why,
        }


def the_model(settings: Any) -> Any | None:
    """The model that writes the offers, when there is one.

    ``None`` means there is nothing to ask: the student turned the
    model off, or no key is set.  The rules answer then, exactly as
    they did before the model was asked.
    """

    choice = str(getattr(settings, "llm_provider", "") or "auto").lower()
    if choice in ("offline", "extractive"):
        return None
    try:
        from .llm.http_providers import GeminiProvider, gemini_keys

        keys = gemini_keys()
    except Exception:  # noqa: BLE001 - no model is not a failure
        return None
    if not keys:
        return None
    try:
        return GeminiProvider(
            model=getattr(settings, "llm_model", "") or "",
            api_key=keys[0],
        )
    except Exception:  # noqa: BLE001 - no model is not a failure
        return None


def the_context(records: Any) -> str:
    """What the model is told about this student, in a few lines.

    Only what is true and only what is useful: the courses they are in,
    the work that is waiting, the groups, and the things that matter.
    A date, a code or a name that is not here must not be invented by
    the model, and it cannot be invented out of nothing.
    """

    lines: list[str] = []
    for course in (getattr(records, "courses", None) or [])[:8]:
        name = str(course.get("name") or "").strip()
        if not name:
            continue
        waiting: list[str] = []
        for work in (course.get("assignments") or [])[:5]:
            title = str(work.get("title") or "").strip()
            if not title:
                continue
            # A lecture slide is not work to be handed in, and the same
            # rule the commands use says so.
            if not is_assignment(work):
                continue
            # And the same rule again: Google's own word for work that is
            # waiting is NOT_TURNED_IN, which contains the words "turned
            # in".
            if is_turned_in(work) or is_given(work):
                continue
            due = str(work.get("due") or "").strip()
            waiting.append(f"{title}" + (f" (due {due})" if due else ""))
        line = f"Course: {name}"
        if waiting:
            line += " -- waiting: " + "; ".join(waiting)
        lines.append(line)

    for group in (getattr(records, "groups", None) or [])[:8]:
        name = str(group.get("name") or "").strip()
        if not name:
            continue
        unread = group.get("unread")
        lines.append(f"Group: {name}" + (f" -- {unread} unread" if unread else ""))

    for item in (getattr(records, "important", None) or [])[:8]:
        title = str(item.get("title") or "").strip()
        if title:
            lines.append(f"Matters: {title}")

    return "\n".join(lines)[:3000]


def the_commands() -> str:
    """The commands PUPA can run, so the offer can be one of them.

    A model asked "what would this student ask next?" and told nothing
    about the assistant answered "Do I qualify for the Mid Exam Makeup
    Assignment?" to the line "what is my cgp".  With the commands in
    front of it, the offer for that line is the CGPA command.
    """

    from . import commands as commands_api

    lines = []
    for command in commands_api.COMMANDS:
        phrases = ", ".join(command.phrases[:5])
        lines.append(f"- {command.title}: {phrases}")
    return "\n".join(lines)


def the_prompt(text: str, context: str) -> str:
    """The words the model is given."""

    return (
        "The student wrote this line:\n"
        f"{text}\n\n"
        "Here is what is true about this student right now:\n"
        f"{context}\n\n"
        "These are the commands the assistant can run:\n"
        f"{the_commands()}\n\n"
        "Write the questions this student would usefully ask next."
    )


def _read(body: str, limit: int) -> list[Offer]:
    """The offers, read out of the model's answer.

    The answer is read the way the model was told to write it, and an
    answer that does not hold that shape is not read at all -- the
    rules answer instead.
    """

    found: list[Offer] = []
    for line in body.splitlines():
        line = line.strip()
        if not line:
            continue
        line = re.sub(r"^(?:[-*•]|\d+[.)])\s*", "", line).strip()
        if not line or line.endswith(":"):
            continue
        parts = [part.strip() for part in line.split("|")]
        if len(parts) < 2:
            # A model that wrote the question on a line of its own is
            # still understood -- when the line is a question.  A line
            # that is not a question is the model talking, and it is
            # not an offer.
            question = parts[0].strip("* ")
            if len(question) < 8 or not question.endswith("?"):
                continue
            title = " ".join(question.split()[:5])
            if len(title) > 40:
                title = title[:37].rstrip() + "..."
            found.append(Offer(title=title, question=question, why=""))
            if len(found) >= limit:
                break
            continue
        title = parts[0].strip("* ")
        question = parts[1].strip("* ")
        why = parts[2].strip() if len(parts) > 2 else ""
        if not title or not question:
            continue
        found.append(Offer(title=_a_short_title(title), question=question, why=why))
        if len(found) >= limit:
            break
    return found


def _a_short_title(title: str) -> str:
    """A title short enough to sit on a button.

    The row of chips is **one line** that slides sideways, so a title
    that runs on for half a minute is a title that fills the row and
    pushes every other chip off it.  A title is a label and not a
    sentence -- and the question behind it is asked in full when the
    chip is clicked.
    """

    words = " ".join(str(title or "").split())
    if len(words) > 40:
        words = words[:37].rstrip() + "..."
    return words


def forget() -> None:
    """Throw the held answers away.

    The record moves -- a course is added, an assignment is handed in --
    and the offers that were written for the record of an hour ago are
    not the offers for the record of now.
    """

    with _LOCK:
        _CACHE.clear()


def offers(model: Any, text: str, context: str, *, limit: int = 3) -> list[Offer]:
    """What the model wrote, or nothing at all.

    Nothing at all is the honest answer when there is no model, when the
    model did not answer, or when the answer could not be read.  The
    caller falls back to the rules.
    """

    line = (text or "").strip()
    if not line or model is None:
        return []

    key = line.lower()
    now = time.time()
    with _LOCK:
        held = _CACHE.get(key)
        if held is not None and now - held[0] < CACHE_SECONDS:
            return list(held[1])[:limit]
        if held is not None:
            _CACHE.pop(key, None)

    try:
        model.timeout = TIMEOUT_SECONDS
        result = model.generate(
            the_prompt(line, context),
            system=SYSTEM,
            temperature=0.2,
            max_tokens=500,
        )
    except Exception:  # noqa: BLE001 - a nicety must not fail the answer
        return []
    if not getattr(result, "ok", False):
        return []

    found = _read(str(getattr(result, "text", "") or ""), limit)
    if not found:
        return []
    with _LOCK:
        if len(_CACHE) >= CACHE_LIMIT:
            oldest = min(_CACHE.items(), key=lambda item: item[1][0])[0]
            _CACHE.pop(oldest, None)
        _CACHE[key] = (now, list(found))
    return found


def the_message(text: str, found: list[Offer]) -> str:
    """The recommendation, in the student's words.

    The line the student wrote is said back to them, so the offer is
    about their own ask and not about somebody else's -- and the
    question the model wrote for them is the question that is offered.
    """

    line = (text or "").strip()
    if not found:
        return ""
    best = found[0]
    said = f'You asked: "{line}".' if line else ""
    return f"{said} I would ask instead: **{best.question}**"


#: The words the model is given when the student asks a question that
#: points at the answer before it.
FOLLOW_UP_SYSTEM = """You write the full question a student meant.

The student asked something, was given an answer, and then asked a short question that points at that answer.  Your job is to write the question they actually meant, as a complete question that somebody could answer without reading the conversation.

Rules:
1. The question must be about the same subject as the question before it, unless the student's own words are plainly about something else.
2. Write it the way the student would have written it if they had been thinking clearly.
3. Write one question, and nothing else.  No explanation, no quotation marks, no list.
4. If the student's own words already are a complete question, write them out as they are, with the subject of the previous question filled in."""

FOLLOW_UP_PROMPT = """The student asked before:
{previous}

The answer they were given began:
{answer}

Now the student asks:
{line}

Write the full question they meant."""


def the_full_question(model: Any, line: str, previous: str, answer: str = "") -> str:
    """The question the student meant, written out in full.

    "When?" on its own cannot be answered by anybody: it is a question
    about the answer that came before it.  So the model is asked to write
    the full question, and that is the question that is asked.  The
    student still sees the words they wrote.

    Nothing at all is the honest answer when there is no model or when
    the model's answer cannot be read; the caller asks the question
    before it instead.
    """

    if model is None:
        return ""
    try:
        model.timeout = TIMEOUT_SECONDS
        result = model.generate(
            FOLLOW_UP_PROMPT.format(
                previous=previous,
                answer=(answer or "")[:300],
                line=line,
            ),
            system=FOLLOW_UP_SYSTEM,
            temperature=0.0,
            max_tokens=120,
        )
    except Exception:  # noqa: BLE001 - the old answer is a good enough answer
        return ""
    if not getattr(result, "ok", False):
        return ""

    asked = " ".join(str(getattr(result, "text", "") or "").split()).strip()
    asked = asked.strip('"').strip("'").strip()
    if len(asked) < 8 or not asked.endswith("?"):
        return ""
    return asked


def _chip(offer: Offer) -> dict[str, str]:
    """A chip, in the shape the page reads.

    The shape is written out here and not in two places, because the
    chips are also held for a while -- and a chip that comes back from
    the hold in a different shape is a chip the page cannot read.
    """

    return {"question": offer.question, "title": offer.title, "sub": offer.why}


def the_chips(
    model: Any,
    context: str,
    *,
    limit: int = 4,
    conversation: str = "",
) -> list[dict[str, str]]:
    """The chips under the box, written by the model.

    Each chip is a question the student would usefully ask now, a short
    label for it, and a line saying why it is there.  The questions are
    about this student's own week, and not about the university in
    general.

    **The chips follow the conversation.**  The student asked something,
    PUPA answered it, and the questions that come next are about that
    answer -- so the conversation is given to the model with the
    student's own record, and the chips it writes are about where the
    chat has got to.  A row of chips that never changes as the chat goes
    on is a row of chips the student stops reading.
    """

    if model is None:
        return []
    # The conversation is part of the key, so a new turn in the chat
    # gives new chips and the old ones are not kept.
    key = "chips:" + context[:400] + "|" + conversation[:400]
    now = time.time()
    with _LOCK:
        held = _CACHE.get(key)
        if held is not None and now - held[0] < CACHE_SECONDS:
            return [_chip(offer) for offer in held[1]][:limit]
        if held is not None:
            _CACHE.pop(key, None)

    prompt = (
        "Here is what is true about this student right now:\n"
        f"{context}\n\n"
        + (conversation + "\n\n" if conversation else "")
        + "These are the commands the assistant can run:\n"
        + f"{the_commands()}\n\n"
        + "Write the questions this student would usefully ask next.\n\n"
        + "Each title is at most five words: it sits on a button in a row "
        + "that is one line long, and a title that runs on for half a "
        + "minute pushes every other chip off the row.\n\n"
        + "They are usually NOT one of the commands above: the commands are "
        + "already on the screen, and a chip that repeats one is worth "
        + "nothing. They are about this student's own work, their own groups "
        + "and what is waiting for them."
        + (
            "\n\nThe student is in the middle of a conversation. The chips "
            "must follow it: they are the questions they would ask **next**, "
            "about the answer that has just been given, and not a second "
            "copy of the questions they have already asked."
            if conversation
            else ""
        )
    )
    try:
        model.timeout = TIMEOUT_SECONDS
        result = model.generate(
            prompt, system=SYSTEM, temperature=0.3, max_tokens=500
        )
    except Exception:  # noqa: BLE001 - a nicety must not fail the page
        return []
    if not getattr(result, "ok", False):
        return []

    found = _read(str(getattr(result, "text", "") or ""), limit)
    if not found:
        return []
    with _LOCK:
        if len(_CACHE) >= CACHE_LIMIT:
            oldest = min(_CACHE.items(), key=lambda item: item[1][0])[0]
            _CACHE.pop(oldest, None)
        _CACHE[key] = (now, list(found))
    return [_chip(offer) for offer in found]
