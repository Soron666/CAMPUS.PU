"""What matters, out of everything PUPA reads.

PUPA reads a student's Classroom all day and their WhatsApp groups all
day.  Most of it is not important: a class group where somebody shares
a meme, an assignment that is not due for three weeks, a "good morning"
from a friend.  Telling the student about all of it is the same as
telling them nothing.

So the reading is **tried**, and every item that is kept can say *why* it
was kept:

    "ENG 105 assignment -- due tomorrow and has not been turned in."
    "it mentions a deadline, and it is in a group of this university"

The reason is not decoration.  A student who is told that something is
important is entitled to ask why, and "because the words in it look
important" is a real answer -- as long as it is the answer that was
actually used.  So the score is a sum of named weights, and every weight
carries the words that earned it.

What is **not** here is anything clever.  There is no model here, and
that is on purpose: the words of an exam notice are the words of an exam
notice, and the words of a picture of a cat are not, however clever the
reading of them would be.
"""

from __future__ import annotations

import datetime
import re
from dataclasses import dataclass, field
from typing import Any

from .commands import is_assignment, state_is_unknown
from .integrations.whatsapp import group_name as _group_name_of
from .integrations.whatsapp import group_names as _group_names_of

#: The words that make a thing important, and what each one is worth.
#: The second half of each pair is the reason that is given to the
#: student, so that the reason and the score cannot drift apart.
_WEIGHTS: tuple[tuple[str, int, str], ...] = (
    ("exam", 7, "it mentions an exam"),
    ("midterm", 7, "it mentions a midterm"),
    ("final exam", 7, "it mentions the final exam"),
    ("viva", 7, "it mentions a viva"),
    ("class test", 6, "it mentions a class test"),
    ("quiz", 6, "it mentions a quiz"),
    ("deadline", 7, "it mentions a deadline"),
    ("due date", 7, "it mentions a due date"),
    ("due", 6, "it mentions a due date"),
    ("postponed", 7, "something was postponed"),
    ("rescheduled", 7, "the schedule was changed"),
    ("cancelled", 6, "something was cancelled"),
    ("canceled", 6, "something was cancelled"),
    ("shifted", 5, "the time was changed"),
    ("result", 6, "it is about results"),
    ("marks", 5, "it is about marks"),
    ("grade", 4, "it is about grades"),
    ("admit card", 6, "it is about the admit card"),
    ("scholarship", 5, "it is about a scholarship"),
    ("payment", 5, "it is about a payment"),
    ("registration", 5, "it is about registration"),
    ("notice", 4, "it is a notice"),
    ("circular", 5, "it is a circular"),
    ("assignment", 5, "it is an assignment"),
    ("submission", 5, "it is about a submission"),
    ("submit", 5, "it is about handing something in"),
    ("project", 4, "it is about a project"),
    ("presentation", 4, "it is about a presentation"),
    ("holiday", 5, "it is about a holiday"),
    ("urgent", 6, "it says it is urgent"),
    ("important", 4, "it says it is important"),
    ("fee", 4, "it is about a fee"),
    ("lab", 3, "it is about a lab"),
    ("tomorrow", 3, "it is about tomorrow"),
    ("today", 3, "it is about today"),
)

#: The words that make a group a group of this university.  A message in
#: one of these groups is worth more than the same message in a group of
#: friends, because this is where the university actually speaks.
_UNIVERSITY_WORDS = (
    "presidency",
    "university",
    "pust",
    "department",
    "departmental",
    "batch",
    "semester",
    "sessional",
    "faculty",
    "cse",
    "eng",
    "mat",
    "eee",
    "mba",
    "bba",
    "law",
    "economics",
    "management",
    "accounts",
)

#: An item below this score is not worth the student's attention.
THRESHOLD = 5

#: How long an assignment can be left and still count as "due soon".
SOON_DAYS = 2

#: How much of a message is kept in the list.
_DETAIL_CHARS = 220


@dataclass
class ImportantItem:
    """One thing worth telling the student about."""

    source: str
    title: str
    detail: str
    why: str
    score: int = 0
    when: str = ""
    link: str = ""
    key: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "source": self.source,
            "title": self.title,
            "detail": self.detail,
            "why": self.why,
            "score": self.score,
            "when": self.when,
            "link": self.link,
            "key": self.key,
        }


def _fold(text: str) -> str:
    """Text in lower case, for the words to be looked for in."""

    return re.sub(r"\s+", " ", str(text or "").lower())


def _score_of(text: str) -> tuple[int, list[str]]:
    """The score of a piece of text, and the reasons for it.

    A word that is already counted is not counted twice: "due date" is
    one reason, not "due" and "due date" together, because a student
    told "it mentions a due date, and it mentions a due date" learns
    nothing.
    """

    folded = _fold(text)
    score = 0
    reasons: list[str] = []
    taken: list[tuple[int, int]] = []
    for word, weight, reason in _WEIGHTS:
        found = folded.find(word)
        if found < 0:
            continue
        start, end = found, found + len(word)
        # Skip the word if it is inside one that has already been taken.
        if any(start < taken_end and end > taken_start for taken_start, taken_end in taken):
            continue
        taken.append((start, end))
        score += weight
        reasons.append(reason)
    return score, reasons


def is_university_group(name: str) -> bool:
    """Is this a group where this university speaks?"""

    folded = _fold(name)
    return any(word in folded for word in _UNIVERSITY_WORDS)


def _as_date(value: str) -> datetime.date | None:
    """A date as Google writes it: "2026-12-18" or "2026-12-18T09:00:00Z"."""

    match = re.match(r"(\d{4})-(\d{2})-(\d{2})", str(value or "").strip())
    if not match:
        return None
    try:
        return datetime.date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
    except ValueError:
        return None


def _turned_in(work: dict[str, Any]) -> bool:
    """Has the student handed this in?

    It is the same reading the commands use, because a piece of work
    that has been handed in must not be called important for being
    overdue in one place and not called important in the other.
    """

    from .commands import is_turned_in

    return is_turned_in(work)


def triage_classroom(
    courses: list[dict[str, Any]],
    today: datetime.date | None = None,
) -> list[ImportantItem]:
    """The coursework worth telling the student about.

    The two things that make an assignment important are the words in it
    -- "final exam submission" -- and the clock: something that is due
    tomorrow and has not been handed in is important even when its title
    says nothing at all.
    """

    now = today or datetime.date.today()
    found: list[ImportantItem] = []
    for course in courses or []:
        course_name = str(course.get("name") or "").strip()
        for work in course.get("assignments") or []:
            # A lecture slide is not work to be done, and it is not
            # important.
            if not is_assignment(work):
                continue
            title = str(work.get("title") or "").strip()
            if not title:
                continue
            score, reasons = _score_of(f"{title} {work.get('description', '')}")
            due = str(work.get("due") or "")
            date = _as_date(due)
            if date is not None and not _turned_in(work):
                days = (date - now).days
                # The reason says what is known.  A record that says
                # nothing about the state is not a record that says
                # the student did nothing, and the reason is read to
                # the student as it stands.
                unknown = state_is_unknown(work)
                if days < 0:
                    score += 8
                    if unknown:
                        reasons.append(
                            "it is past its due date, and the classroom does not say "
                            "whether it has been turned in"
                        )
                    else:
                        reasons.append(
                            "it is past its due date and has not been turned in"
                        )
                elif days <= SOON_DAYS:
                    score += 6
                    if unknown:
                        reasons.append(
                            "it is due soon, and the classroom does not say whether "
                            "it has been turned in"
                        )
                    else:
                        reasons.append(
                            "it is due soon and has not been turned in"
                        )
            if score < THRESHOLD:
                continue
            found.append(
                ImportantItem(
                    source="Google Classroom",
                    title=f"{course_name} — {title}" if course_name else title,
                    detail=str(work.get("description") or "")[:_DETAIL_CHARS],
                    why=" and ".join(reasons) if reasons else "it was read from your classroom",
                    score=score,
                    when=due,
                    link=str(work.get("link") or ""),
                    key=f"classroom:{course_name}:{title}",
                )
            )
    return found


def triage_whatsapp(
    messages: list[dict[str, Any]],
    groups: list[dict[str, Any]] | None = None,
) -> list[ImportantItem]:
    """The messages worth telling the student about.

    A message in a group of this university is worth more than the same
    message anywhere else, and a message with a file on it is worth more
    than one without: the file is the part that has to be opened.
    """

    university = {
        str(group.get("name") or "").strip()
        for group in (groups or [])
        if isinstance(group, dict) and is_university_group(str(group.get("name") or ""))
    }
    # The names of the groups, by their identifiers.  A message out of the
    # phone's history carries the identifier and nothing else, and
    # "120363430277722567@g.us" is not a name: the student cannot look it
    # up, and it says nothing about which class the message was about.
    names = _group_names_of(groups)

    found: list[ImportantItem] = []
    for message in messages or []:
        text = str(message.get("text") or "").strip()
        if not text:
            continue
        group = _group_name_of(message, names)
        score, reasons = _score_of(text)
        if group and group in university:
            score += 4
            reasons.append("it is in a group of this university")
        if message.get("media") or message.get("media_name"):
            score += 4
            reasons.append("there is a file on it")
        if score < THRESHOLD:
            continue
        sender = str(message.get("from") or "someone").strip()
        title = f"{group}: {sender}" if group else sender
        found.append(
            ImportantItem(
                source="WhatsApp",
                title=title,
                detail=text[:_DETAIL_CHARS],
                why=" and ".join(reasons) if reasons else "it was read from your groups",
                score=score,
                when=str(message.get("timestamp") or ""),
                link="",
                key=f"whatsapp:{message.get('id') or title}:{text[:40]}",
            )
        )
    return found


def triage(
    courses: list[dict[str, Any]] | None = None,
    messages: list[dict[str, Any]] | None = None,
    groups: list[dict[str, Any]] | None = None,
    today: datetime.date | None = None,
) -> list[ImportantItem]:
    """Everything that matters, most important first."""

    found = triage_classroom(courses or [], today)
    found += triage_whatsapp(messages or [], groups or [])
    found.sort(key=lambda item: (-item.score, item.title))
    return found


def digest(items: list[ImportantItem]) -> str:
    """The important things, as one paragraph for the bubble under PUPA."""

    lines = []
    for item in items[:3]:
        lines.append(f"{item.title} ({item.why})")
    if not lines:
        return ""
    return " ".join(lines)


__all__ = [
    "ImportantItem",
    "THRESHOLD",
    "digest",
    "is_university_group",
    "triage",
    "triage_classroom",
    "triage_whatsapp",
]
