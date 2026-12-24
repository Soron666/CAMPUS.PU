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

from .commands import as_date, classroom_url, is_assignment
from .commands import is_university_group, state_is_unknown
from .integrations.whatsapp import group_name as _group_name_of
from .integrations.whatsapp import group_names as _group_names_of
from .integrations.whatsapp import sender_name as _sender_name_of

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

#: An item below this score is not worth the student's attention.
THRESHOLD = 5

#: How long an assignment can be left and still count as "due soon".
SOON_DAYS = 2

#: How much of a message is kept in the list.
_DETAIL_CHARS = 220

#: How much a thing is needed now, when the clock says so.
#:
#: The score says whether a thing matters **at all** -- the words in it.
#: The need says whether it matters **now**: what is due today outranks
#: what is due next month, and what arrived an hour ago outranks what
#: arrived last month.  The two ladders are interleaved on purpose, so
#: that an action needed today outranks information, and information
#: from today outranks work that is due next week.
NEED_OVERDUE = 100
NEED_TODAY = 90
NEED_TOMORROW = 80
NEED_THREE_DAYS = 65
NEED_WEEK = 45
NEED_MONTH = 25
NEED_LATER = 15
NEED_ANYTIME = 10

NEED_JUST_NOW = 70
NEED_TODAY_MESSAGE = 55
NEED_THREE_DAYS_MESSAGE = 40
NEED_WEEK_MESSAGE = 25
NEED_OLD_MESSAGE = 10


def _need_of_a_work(date: datetime.date | None, now: datetime.date) -> int:
    """How much this piece of work is needed now.

    The clock is the answer, and the clock is the student's own.  Work
    that is past its due date is the most needed thing there is, and
    work that is due in a month is barely needed at all.
    """

    if date is None:
        return NEED_ANYTIME
    days = (date - now).days
    if days < 0:
        return NEED_OVERDUE
    if days == 0:
        return NEED_TODAY
    if days == 1:
        return NEED_TOMORROW
    if days <= 3:
        return NEED_THREE_DAYS
    if days <= 7:
        return NEED_WEEK
    if days <= 30:
        return NEED_MONTH
    return NEED_LATER


def _moment_of(timestamp: str) -> datetime.datetime | None:
    """When a message was sent, when it says.

    The phone writes the time in UTC and the student's own clock is
    theirs, so the two are compared as moments and not as clock faces.
    """

    text = str(timestamp or "").strip()
    if not text:
        return None
    try:
        moment = datetime.datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=datetime.timezone.utc)
    return moment


def _need_of_a_message(timestamp: str, now: datetime.datetime) -> int:
    """How much this message is needed now.

    A message that arrived an hour ago is about what is happening now;
    one that arrived last month is about what happened then.
    """

    moment = _moment_of(timestamp)
    if moment is None:
        return NEED_OLD_MESSAGE
    hours = (now - moment).total_seconds() / 3600.0
    if hours < 2:
        return NEED_JUST_NOW
    if hours < 24:
        return NEED_TODAY_MESSAGE
    if hours < 72:
        return NEED_THREE_DAYS_MESSAGE
    if hours < 168:
        return NEED_WEEK_MESSAGE
    return NEED_OLD_MESSAGE





@dataclass
class ImportantItem:
    """One thing worth telling the student about."""

    source: str
    title: str
    detail: str
    why: str
    score: int = 0
    #: How much this is needed **now**, as the clock says it.  The score
    #: says whether it matters at all; the need says whether it matters
    #: today.
    need: int = 0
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
            "need": self.need,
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
            date = as_date(due)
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
                            "it is past its due date, and the submission status could not be "
                            "verified from the available Classroom data"
                        )
                    else:
                        reasons.append(
                            "it is past its due date and has not been turned in"
                        )
                elif days <= SOON_DAYS:
                    score += 6
                    if unknown:
                        reasons.append(
                            "it is due soon, and the submission status could not be "
                            "verified from the available Classroom data"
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
                    need=0 if _turned_in(work) else _need_of_a_work(date, now),
                    when=due,
                    link=str(work.get("link") or "")
                    or classroom_url(str(course.get("id") or "")),
                    key=f"classroom:{course_name}:{title}",
                )
            )
    return found


def triage_whatsapp(
    messages: list[dict[str, Any]],
    groups: list[dict[str, Any]] | None = None,
    links: list[dict[str, Any]] | None = None,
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

    # The address of the sheet or the meeting that came with a message.
    # That is the thing the student has to open, and a message that
    # carried one is the one worth opening.
    addresses: dict[str, str] = {}
    for link in links or []:
        if not isinstance(link, dict):
            continue
        address = str(link.get("url") or "").strip()
        message_id = str(link.get("message_id") or "").strip()
        if address and message_id:
            addresses.setdefault(message_id, address)

    now = datetime.datetime.now(datetime.timezone.utc)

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
        # The name of the person, or nothing at all when the phone
        # did not say who it was.  A group identifier is never a
        # name: a student cannot look one up.
        sender = _sender_name_of(message, "")
        if group:
            # "CSE437: someone in the group" is not a line anybody
            # reads, and the name of the group is.
            title = f"{group}: {sender}" if sender else group
        else:
            title = sender or "someone"
        found.append(
            ImportantItem(
                source="WhatsApp",
                title=title,
                detail=text[:_DETAIL_CHARS],
                why=" and ".join(reasons) if reasons else "it was read from your groups",
                score=score,
                need=_need_of_a_message(str(message.get("timestamp") or ""), now),
                when=str(message.get("timestamp") or ""),
                link=addresses.get(str(message.get("id") or ""), ""),
                key=f"whatsapp:{message.get('id') or title}:{text[:40]}",
            )
        )
    return found


def triage(
    courses: list[dict[str, Any]] | None = None,
    messages: list[dict[str, Any]] | None = None,
    groups: list[dict[str, Any]] | None = None,
    today: datetime.date | None = None,
    links: list[dict[str, Any]] | None = None,
) -> list[ImportantItem]:
    """Everything that matters, most important first."""

    found = triage_classroom(courses or [], today)
    found += triage_whatsapp(messages or [], groups or [], links or [])
    # What the student needs now comes first, and the score says what is
    # worth saying at all: a message from last month about marks is not
    # ahead of the assignment that is due tomorrow.
    found.sort(key=lambda item: (-item.need, -item.score, item.title))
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
