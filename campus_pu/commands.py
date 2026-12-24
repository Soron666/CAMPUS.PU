"""The things the student can tell PUPA to do.

The shape is borrowed from Ultron (github.com/AbuZar-Ansarii/Ultron): a
persona, a set of tools, and a trigger that runs a tool.  What is
borrowed is the shape, not the code and not the persona.

Every command is a **fetch and a format**:

* the fetch is the student's own connected services -- Google
  Classroom, Google Calendar, the linked WhatsApp phone -- and nothing
  else;
* the format is written by this file, not by a language model.

A command that went through a language model first would be slower, and
it would be less exact: the model would have to be told the shape of a
due date, and a due date does not need to be told anything.

Every command answers with the same four things: a title, the text, the
source it was read from, and a link.  The interface shows them next to
the answer, the way a citation is shown next to an answer.
"""

from __future__ import annotations

import datetime
import re
from dataclasses import dataclass, field
from typing import Any, Callable

from .integrations.whatsapp import group_name as _group_name_of
from .integrations.whatsapp import group_names as _group_names_of
from .integrations.whatsapp import sender_name as _sender_name_of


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


def is_university_group(name: str) -> bool:
    """Is this a group where this university speaks?"""

    folded = re.sub(r"\s+", " ", str(name or "").lower())
    return any(word in folded for word in _UNIVERSITY_WORDS)


@dataclass
class Records:
    """What the commands are allowed to look at.

    The student's own connected services, and nothing else.  A command
    that needed a fact that is not in here would have to ask a language
    model instead, and then it would be a question and not a command.

    ``unread_sources`` names the services that could not be read, so a
    command can say "your Google Classroom is not connected" rather than
    quietly answering with a short list and letting the student think
    that the short list is the whole truth.
    """

    courses: list[dict[str, Any]] = field(default_factory=list)
    events: list[dict[str, Any]] = field(default_factory=list)
    groups: list[dict[str, Any]] = field(default_factory=list)
    messages: list[dict[str, Any]] = field(default_factory=list)
    #: The files that arrived on the linked phone.  A file is a notice
    #: as often as it is a picture, and a student who asks what they
    #: have missed has to be told about it.
    media: list[dict[str, Any]] = field(default_factory=list)
    unread_sources: list[str] = field(default_factory=list)
    #: The credit hours of each course, keyed by the name of the course,
    #: as the university's own credit distribution gives them.  A course
    #: that is not in here is a course whose credits are **unknown** --
    #: it is never a course with no credits, and no credit number is
    #: ever invented to fill the gap.
    credits: dict[str, float] = field(default_factory=dict)
    #: What the student has told PUPA about herself: her name, her
    #: semester, and the rest of it.  It is her own account's record, and
    #: it is never a fact about anybody else.
    profile: list[dict[str, Any]] = field(default_factory=list)
    #: The reminders the student has asked for, and the moment of each.
    reminders: list[dict[str, Any]] = field(default_factory=list)
    #: The things worth telling the student about, out of everything that
    #: was read.
    important: list[dict[str, Any]] = field(default_factory=list)
    #: The student's earlier conversations, with their titles.
    chats: list[dict[str, Any]] = field(default_factory=list)
    #: The class links the teachers sent in their messages: the sheets,
    #: the meetings and the Zoom rooms.  They are in the account's own
    #: record, so they can be asked for later and not only when they
    #: arrive.
    class_links: list[dict[str, Any]] = field(default_factory=list)
    #: The pages of the open web that PUPA looked up for this account.
    #: A question the university does not publish is answered from the web,
    #: and the page it was answered from is kept -- so the student can see
    #: what was looked up and go to the page themselves.
    web_notes: list[dict[str, Any]] = field(default_factory=list)
    #: The student's own exams, from their own register: the course, the
    #: day, the time and the room.  **An exam is not an assignment** and
    #: it is not in the classroom, so a command that says what is due
    #: has to look in the register as well -- a student with two exams on
    #: Friday and three assignments due tomorrow is to be told about
    #: both.
    exams: list[dict[str, Any]] = field(default_factory=list)
    #: The courses the student is registered in **right now**, from their
    #: own register: the course, the title, the section, the credit and
    #: the faculty.  It is the one place a course of theirs is named
    #: with everything the university knows about it.
    registered: list[dict[str, Any]] = field(default_factory=list)
    #: When their classes meet: the course, the day, the time and the
    #: room.
    schedule: list[dict[str, Any]] = field(default_factory=list)
    #: The results they have: the course, the term and the grade.
    results: list[dict[str, Any]] = field(default_factory=list)
    #: How the current Classroom read ended, as determined from this
    #: signed-in account's Google slots rather than from an empty list.
    classroom_status: str = ""
    classroom_reason: str = ""
    classroom_notice: str = ""


@dataclass
class CommandResult:
    """What a command produced."""

    title: str
    text: str
    source: str = ""
    link: str = ""
    notes: list[str] = field(default_factory=list)


#: The states Google Classroom uses for a student's own submission.
#:
#: "completed" is here because the Classwork list writes "Completed
#: Assignment" for work the student has handed in, and "late" is here
#: because Google writes the state ``LATE`` for work that was handed
#: in late.  Both are work the student has done.
_TURNED_IN = ("turned in", "returned", "completed")
_GIVEN = ("graded",)

#: The state Google Classroom writes when a piece of work has not been
#: handed in.  It is checked first, because "not turned in" contains
#: "turned in", and a work that was never handed in is not a work that
#: was handed in.
_NOT_TURNED_IN = ("not turned in", "created")


def submission_state(work: dict[str, Any]) -> str:
    """The state of a piece of coursework, in words a person would use.

    Google writes its states in capitals with underscores --
    ``TURNED_IN``, ``NOT_TURNED_IN``, ``GRADED`` -- and the two ends of
    that alphabet are one word apart.  So the underscores become spaces
    and the words are read as words, and every place that has to know
    whether a student handed something in reads it the same way.
    """

    submission = str(work.get("submission_state") or "").lower()
    submission = submission.replace("_", " ").strip()
    if submission:
        return submission
    state = str(work.get("state") or "").lower()
    state = state.replace("_", " ").strip()
    # Google courseWork publication states do not describe this student's submission.
    # Older cached records may have stored them in ``state``.
    return "" if state in {"published", "draft", "deleted"} else state


def is_turned_in(work: dict[str, Any]) -> bool:
    """Has the student handed this in?

    The answer has to be "no" for a piece of work that is still waiting
    for them, and Google's own word for that is ``NOT_TURNED_IN`` --
    which contains the word "turned in".  The negative is checked first
    so that a student is never told they handed in something they did
    not.
    """

    state = submission_state(work)
    if any(mark in state for mark in _NOT_TURNED_IN):
        return False
    if any(mark in state for mark in _TURNED_IN):
        return True
    # Google's own word for work that was handed in late is LATE, and
    # it is a whole word: a state is never a sentence.
    return "late" in state.split()


def is_given(work: dict[str, Any]) -> bool:
    """Has this been marked by the teacher?"""

    state = submission_state(work)
    return any(mark in state for mark in _GIVEN)


def state_is_unknown(work: dict[str, Any]) -> bool:
    """Does the record say nothing about what the student did?

    A record that says nothing is not a record that says the student
    did nothing.  The Classwork list leaves the state off a piece of
    work when it has nothing to say about it, and the old Classroom
    wrote states this reader has never heard of.  When the state is
    unknown, the student is told that it is unknown.
    """

    return not submission_state(work)


def state_in_words(work: dict[str, Any]) -> str:
    """What the student did with a piece of work, in plain words.

    One place decides how a state is said, so that the commands and
    the passage the model reads cannot say two different things
    about the same piece of work.
    """

    state = submission_state(work)
    if not state:
        return (
            "the submission status could not be verified from the available "
            "Classroom data"
        )
    if "not turned in" in state or state == "created":
        return "not turned in"
    if "missing" in state:
        return "not turned in -- the classroom shows it as missing"
    if state == "late":
        return "turned in late"
    if "turned in late" in state:
        return "turned in late"
    if "graded" in state:
        return "graded"
    if "returned" in state:
        return "returned"
    if "completed" in state:
        return "turned in -- the classroom shows it as completed"
    if "turned in" in state:
        return "turned in"
    if "draft" in state:
        return "still a draft"
    return f"the classroom says: {state}"


def _today() -> datetime.date:
    """The day it is, in the student's own time.

    The machine is the student's own, and its clock is their clock, so
    "today" means their today and not the one in Greenwich.  Between
    midnight and six in the morning those are different days, and a
    student told that nothing is due today when it is due in four
    hours has been told something untrue.
    """

    return datetime.datetime.now().date()


def _days_off(date: datetime.date, today: datetime.date) -> str:
    """How far off a day is, in the words a student would use."""

    days = (date - today).days
    if days == 0:
        return "today"
    if days == 1:
        return "tomorrow"
    if days == -1:
        return "yesterday"
    if days < 0:
        return f"{abs(days)} days late"
    if days < 7:
        return f"in {days} days"
    if days < 14:
        return "in a week"
    return f"in {days} days"


def _overdue(date: datetime.date, today: datetime.date) -> str:
    """How late something is.

    "Yesterday" is a fact about the calendar; "a day late" is a fact
    about the student's work, and it is the one that matters when the
    question is what is waiting.
    """

    days = (today - date).days
    if days <= 0:
        return "due today"
    if days == 1:
        return "a day late"
    return f"{days} days late"


#: The date the classroom's **API** writes: "2026-12-18" (and
#: "2026-12-18T09:00:00Z" after it).
_ISO_DATE = re.compile(r"(\d{4})-(\d{1,2})-(\d{1,2})")

#: The date the classroom's **page** writes: "Dec 12, 6:00 AM".  The day
#: and the month, and no year -- the page shows the day of the month it
#: is in, and the year is the year the course is running in.
_MONTH_FIRST = re.compile(r"([A-Za-z]{3,9})\s+(\d{1,2})(?:\s*,?\s*(\d{2,4}))?")
_DAY_FIRST = re.compile(r"(\d{1,2})\s+([A-Za-z]{3,9})(?:\s*,?\s*(\d{2,4}))?")

#: The months, as the classroom writes them.
_MONTHS = {
    "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3,
    "apr": 4, "april": 4, "may": 5, "jun": 6, "june": 6, "jul": 7, "july": 7,
    "aug": 8, "august": 8, "sep": 9, "sept": 9, "september": 9, "oct": 10,
    "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12,
}

#: The days the classroom's own page writes by name, and how far
#: off today each of them is.  The page writes "Tomorrow, 6:00 AM"
#: for the day after today, and a date that is not read is a piece of
#: work the student is never told about.
_RELATIVE_DAYS: dict[str, int] = {
    "today": 0,
    "tomorrow": 1,
    "yesterday": -1,
}


def as_date(value: str) -> datetime.date | None:
    """A date as the classroom writes it.

    The API writes "2026-12-18" (and "2026-12-18T09:00:00Z" after it),
    and the page the browser reads writes "Dec 12, 6:00 AM" -- the day
    and the month, and **no year**.

    A date without a year is the one nearest to today: a due date in
    the semester that is running is a few days away, and a due date that
    has passed is a few weeks ago.

    Both spellings have to be read, because a piece of work whose date
    is not read is a piece of work the student is never told about:
    three assignments were due "Dec 12, 6:00 AM", the date was not
    read, and the answer was "nothing is missing".
    """

    text = str(value or "").strip()
    if not text:
        return None

    # The classroom's own page writes the days around today by
    # name: "Today, 6:00 AM", "Tomorrow, 6:00 AM".  Three
    # assignments were due "Tomorrow, 6:00 AM", the date was not
    # read, and the answer was "nothing is due in the next seven
    # days" -- which is the one answer a student must never be
    # given when the work is due tomorrow.
    lowered = text.lower()
    if lowered.startswith("due "):
        lowered = lowered[4:].lstrip()
    for word, offset in _RELATIVE_DAYS.items():
        if lowered.startswith(word) and not lowered[len(word):len(word) + 1].isalnum():
            return datetime.date.today() + datetime.timedelta(days=offset)

    match = _ISO_DATE.search(text)
    if match:
        try:
            return datetime.date(
                int(match.group(1)), int(match.group(2)), int(match.group(3))
            )
        except ValueError:
            return None

    # The day before the month ("12 Dec 2026") is tried first, because
    # the month-first spelling reads it as the twentieth of December:
    # "Dec 2026" is a month and two digits.  A name that is not a month
    # is not a date -- "Dec 12, 6:00 AM" has "AM" next to the minutes
    # -- so the other spelling is tried when the first one does not
    # hold a month.
    day = ""
    name = ""
    year = ""
    match = _DAY_FIRST.search(text)
    if match and _MONTHS.get(str(match.group(2)).strip().lower()):
        day, name, year = match.group(1), match.group(2), match.group(3)
    else:
        match = _MONTH_FIRST.search(text)
        if not match:
            return None
        name, day, year = match.group(1), match.group(2), match.group(3)

    month = _MONTHS.get(str(name).strip().lower())
    if not month:
        return None
    try:
        day_number = int(day)
    except ValueError:
        return None
    if year:
        try:
            whole = int(year)
            if len(year) == 2:
                # The university writes the year in two digits:
                # "18 Dec, 26".
                whole += 2000
            return datetime.date(whole, month, day_number)
        except ValueError:
            return None
    return _the_nearest(month, day_number)


def _the_nearest(month: int, day: int) -> datetime.date | None:
    """The occurrence of that day nearest to today.

    A due date without a year is in the semester that is running, or it
    has passed -- and the two cannot be told apart from the text
    alone.  The nearest occurrence is the right one in both cases: a due
    date eight days away is eight days away, and a due date six weeks
    ago is six weeks ago.
    """

    today = datetime.date.today()
    best: datetime.date | None = None
    for year in (today.year - 1, today.year, today.year + 1):
        try:
            candidate = datetime.date(year, month, day)
        except ValueError:
            continue
        if best is None or abs((candidate - today).days) < abs((best - today).days):
            best = candidate
    return best


def _nice_date(value: str) -> str:
    """A date as a student reads it: "18 Dec 2026"."""

    date = as_date(value)
    if date is None:
        return str(value or "no date")
    return date.strftime("%d %b %Y").lstrip("0")


#: The kinds of piece of coursework that are work the student hands
#: in.  The Classwork tab holds materials as well as assignments -- a
#: lecture slide, a course outline, a recording of the class -- and
#: calling those assignments tells the student they have work to do
#: that they do not have: "What assignments do I have?" came back with
#: fifteen things, twelve of them lectures.
_ASSIGNMENT_KINDS = frozenset(
    {
        "assignment",
        "question",
        "short_answer_question",
        "multiple_choice_question",
        "quiz",
        "project",
    }
)

#: The kinds that are not work to be handed in.
_MATERIAL_KINDS = frozenset(
    {"material", "topic", "announcement", "course_work", "text", "lesson"}
)

#: The titles that say a thing is a lecture, for when Google did not
#: say what kind it is.  The course name is often in front of the name
#: of the thing -- "CSE437 Course Outline" -- so the words are looked
#: for anywhere in the title.
_MATERIAL_TITLES = re.compile(
    r"\b(lectures?|slides?|course outline|class recording|recordings?|handout)\b",
    re.IGNORECASE,
)


def is_assignment(work: dict[str, Any]) -> bool:
    """Is this piece of coursework work the student hands in?

    Google writes the kind of a piece of coursework in ``workType``
    (the API) and in ``data-stream-item-type`` (the page), and the
    reader keeps it.  A material is not an assignment.
    """

    kind = str(work.get("type") or "").strip().lower()
    if kind in _ASSIGNMENT_KINDS:
        return True
    if kind in _MATERIAL_KINDS:
        return False
    title = str(work.get("title") or "").strip()
    return not _MATERIAL_TITLES.search(title)


def _every_assignment(courses: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Every assignment of every course, with its course's name on it.

    A material is left out: it is not work to be handed in.
    """

    items: list[dict[str, Any]] = []
    for course in courses:
        for work in course.get("assignments") or []:
            if not is_assignment(work):
                continue
            entry = dict(work)
            entry["course"] = course.get("name", "")
            entry["course_id"] = course.get("id", "")
            items.append(entry)
    return items


def _is_turned_in(work: dict[str, Any]) -> bool:
    """Has the student handed this in?  See :func:`is_turned_in`."""

    return is_turned_in(work)


def _is_given(work: dict[str, Any]) -> bool:
    """Has this been marked?  See :func:`is_given`."""

    return is_given(work)


def _classroom_status_notice(records: Records) -> str:
    """Say what the signed-in account says about an unavailable Classroom."""

    status = records.classroom_status
    if status == "needs_sign_in":
        return (
            "Google Classroom is connected, but its saved Google session is "
            "not signed in. Sign in again on the Google card; adding another "
            "account is not needed."
        )
    if status == "read_failed":
        reason = f" Reason: {records.classroom_reason}" if records.classroom_reason else ""
        return (
            "Google Classroom is connected, but the latest read failed."
            + reason
            + " Try again; reconnecting is not needed."
        )
    if status == "empty":
        return (
            "Google Classroom is connected, but the latest read returned no "
            "course data. This may mean the account has no classrooms or the "
            "read was incomplete; it does not mean the account is disconnected."
        )
    if status == "stale":
        return records.classroom_notice or (
            "Google Classroom could not be read just now; this answer uses an "
            "older reading."
        )
    if status == "available":
        return ""
    if status not in ("", "not_connected"):
        return ""
    if "Google Classroom" in records.unread_sources:
        return (
            "Google Classroom is not connected for this account, so this list "
            "is empty because it could not be read -- not because there is "
            "nothing. Connect Google Classroom and ask again."
        )
    return ""


def _not_connected(records: Records, source: str) -> str:
    """The sentence a command says when its source could not be read."""

    if source == "Google Classroom":
        return _classroom_status_notice(records)
    if source in records.unread_sources:
        return (
            f"{source} is not connected for this account, so this list is "
            f"empty because it could not be read -- not because there is "
            f"nothing. Connect {source} and ask again."
        )
    return ""


# ----------------------------------------------------------------------
# The commands
# ----------------------------------------------------------------------


def _classrooms(records: Records, phrase: str = "") -> CommandResult:
    courses = records.courses
    if not courses:
        return CommandResult(
            "Your classrooms",
            _not_connected(records, "Google Classroom")
            or "No classroom is connected to this account yet.\n\n"
            "Connect Google Classroom in your account and PUPA can list your "
            "courses, your assignments and what you have missed.",
            source="Google Classroom",
        )
    lines = []
    for course in courses:
        count = len(
            [work for work in (course.get("assignments") or []) if is_assignment(work)]
        )
        lines.append(
            f"- **{course.get('name', '')}**"
            + (f" ({course['section']})" if course.get("section") else "")
            + (f" -- {course['teacher']}" if course.get("teacher") else "")
            + f" -- {count} assignment" + ("" if count == 1 else "s")
        )
    return CommandResult(
        "Your classrooms",
        "These are the classrooms linked to your account:\n\n" + "\n".join(lines),
        source="Google Classroom",
    )


def _assignments(records: Records, phrase: str = "") -> CommandResult:
    works = _every_assignment(records.courses)
    if not works:
        return CommandResult(
            "Your assignments",
            _not_connected(records, "Google Classroom")
            or "There is no assignment in any of your classrooms right now.",
            source="Google Classroom",
        )
    works.sort(key=lambda work: (str(work.get("due") or "9999"), work.get("title", "")))
    lines = []
    for work in works:
        state = state_in_words(work)
        line = (
            f"- **{work.get('title', '')}** -- {work.get('course', '')}, "
            f"due {_nice_date(work.get('due', ''))} -- {state}"
        )
        if work.get("link"):
            line += f" -- [open it]({work['link']})"
        lines.append(line)
    return CommandResult(
        "Your assignments",
        f"Here are the {len(works)} assignment(s) in your classrooms:\n\n"
        + "\n".join(lines),
        source="Google Classroom",
    )


def _when(stamp: str) -> str:
    """A time as a student reads it: "04 Dec, 18:54".

    The record keeps the time in UTC, and the service runs on the
    student's own machine, so the time is the student's own time.
    """

    text = str(stamp or "").strip()
    if not text:
        return ""
    try:
        moment = datetime.datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return text
    if moment.tzinfo is None:
        return moment.strftime("%d %b, %H:%M").lstrip("0")
    return moment.astimezone().strftime("%d %b, %H:%M").lstrip("0")


def _newest_messages(records: Records, limit: int = 5) -> list[str]:
    """The newest messages of the groups, one line each.

    A message in a group is what the student has missed; a message in a
    chat is not (there is no group to have missed it in), so the ones
    without a group are left out.
    """

    messages = [
        message
        for message in records.messages
        if str(message.get("group") or "").strip()
        and str(message.get("text") or "").strip()
    ]
    ordered = sorted(
        messages, key=lambda message: str(message.get("timestamp") or ""), reverse=True
    )
    # The groups of this university come first.  A message in one of them
    # is what the student is missing, and a message in a group of friends
    # is not, even when it is newer.  The sort is stable, so the newest
    # messages are still the newest within each of the two.
    ordered.sort(
        key=lambda message: 0
        if is_university_group(str(message.get("group") or ""))
        else 1
    )
    lines: list[str] = []
    for message in ordered[:limit]:
        group = str(message.get("group") or "").strip()
        who = _sender_name_of(message).strip()
        stamp = _when(message.get("timestamp"))
        text = " ".join(str(message.get("text") or "").split())
        line = f"- **{group}** -- {who}"
        if stamp:
            line += f" ({stamp})"
        lines.append(f"{line}: {text[:180]}")
    return lines


def _newest_links(records: Records, limit: int = 5) -> list[str]:
    """The sheets and the meetings that arrived, with their addresses.

    The address is in the line itself, so the student can open it from
    the answer: a notification the student cannot act on is a
    notification the student has to go and look for.
    """

    links = [
        link for link in records.class_links if str(link.get("url") or "").strip()
    ]
    ordered = sorted(
        links, key=lambda link: str(link.get("timestamp") or ""), reverse=True
    )
    # The group a link came in is sometimes only its identifier, and
    # "120363410108310459@g.us" is not a name the student can look up.
    names = _group_names_of(records.groups)
    lines: list[str] = []
    for link in ordered[:limit]:
        kind = str(link.get("kind") or "link").strip()
        address = str(link.get("url") or "").strip()
        group = _group_name_of({"group": str(link.get("group") or "")}, names)
        stamp = _when(link.get("timestamp"))
        line = f"- **{kind.capitalize()}** -- [open it]({address})"
        if group:
            line += f" -- {group}"
        if stamp:
            line += f" ({stamp})"
        lines.append(line)
    return lines


def _newest_files(records: Records, limit: int = 5) -> list[str]:
    """The files that arrived on the phone, the newest of them last.

    A file that was read is a notice, and the first of its words are
    what it says.  A file that could not be read says so -- it is kept
    as it arrived, and there are no words in it to read.
    """

    files = [item for item in records.media if str(item.get("name") or "").strip()]
    # A file that could be read is a notice: the first of its words are
    # what it says.  A file that could not be read -- a video, a voice
    # note -- is kept as it arrived, and there are no words in it, so it
    # is counted and not listed.
    readable = [item for item in files if str(item.get("text") or "").strip()]
    unreadable = [item for item in files if not str(item.get("text") or "").strip()]
    lines: list[str] = []
    for item in readable[-limit:]:
        name = str(item.get("name") or "").strip()
        text = " ".join(str(item.get("text") or "").split())
        lines.append(f"- **{name}** -- {text[:160]}")
    if unreadable:
        lines.append(
            f"- and {len(unreadable)} more file(s) came in that I could not read "
            "(a video or a voice note)."
        )
    return lines


def classroom_url(course_id: str) -> str:
    """The classroom page of one course.

    The course's own id is in the record, so the page the student is
    sent to is the page they already use.  A notice with no address is
    a notice the student has to go and look for.
    """

    identifier = str(course_id or "").strip()
    if not identifier:
        return ""
    return f"https://classroom.google.com/c/{identifier}"


def _classroom_url(work: dict[str, Any]) -> str:
    """The classroom page a piece of work is in."""

    return classroom_url(str(work.get("course_id") or ""))


def _the_newest_message(records: Records) -> str:
    """The newest message of a group, in one sentence.

    "3 unread messages in your WhatsApp groups" says that something
    happened and not what.  The one line of the newest message is what
    makes the notice worth reading.
    """

    messages = [
        message
        for message in records.messages
        if str(message.get("group") or "").strip()
        and str(message.get("text") or "").strip()
    ]
    if not messages:
        return ""
    newest = max(messages, key=lambda message: str(message.get("timestamp") or ""))
    group = str(newest.get("group") or "").strip()
    who = _sender_name_of(newest).strip()
    text = " ".join(str(newest.get("text") or "").split())[:140]
    where = f" in {group}" if group else ""
    return f'The newest: {who}{where} wrote "{text}".'


def _newest_link_url(records: Records) -> str:
    """The address of the newest sheet or meeting the groups sent."""

    links = [
        link for link in records.class_links if str(link.get("url") or "").strip()
    ]
    if not links:
        return ""
    newest = max(links, key=lambda link: str(link.get("timestamp") or ""))
    return str(newest.get("url") or "").strip()


def _missing(records: Records, phrase: str = "") -> CommandResult:
    """Everything the student has missed.

    Not only the work: the messages that have arrived in the groups, the
    sheets and the meetings that came with them, and the files that came
    to the phone.  A student who asks what they have missed wants the
    whole of it -- the work that is late, and the things that were said
    while they were not looking.
    """

    today = _today()
    works = _every_assignment(records.courses)
    # A piece of work whose state the classroom does not say is not
    # called missed: the record is quiet, and a quiet record is not a
    # saying that the student did nothing.  It is listed apart, with
    # the truth about it.
    overdue = [
        work
        for work in works
        if not _is_turned_in(work)
        and not _is_given(work)
        and not state_is_unknown(work)
        and (date := as_date(work.get("due", ""))) is not None
        and date < today
    ]
    quiet = [
        work
        for work in works
        if not _is_turned_in(work)
        and not _is_given(work)
        and state_is_unknown(work)
        and (date := as_date(work.get("due", ""))) is not None
        and date < today
    ]
    waiting = [
        work
        for work in works
        if not _is_turned_in(work)
        and not _is_given(work)
        and (date := as_date(work.get("due", ""))) is not None
        and date >= today
    ]
    messages = _newest_messages(records)
    links = _newest_links(records)
    files = _newest_files(records)

    if not (overdue or quiet or waiting or messages or links or files):
        text = _not_connected(records, "Google Classroom")
        if not text:
            unread = _unread_total(records)
            if unread:
                text = (
                    "Nothing is missing of the work: every assignment in your "
                    "classrooms has been turned in or graded.\n\n"
                    f"{unread} message(s) in your WhatsApp groups are still "
                    "unread."
                )
            else:
                text = (
                    "Nothing is missing: every assignment in your classrooms has "
                    "been turned in or graded, and nothing has arrived in your "
                    "groups that you have not seen."
                )
        return CommandResult(
            "What you have missed",
            text,
            source="Google Classroom and WhatsApp",
        )
    lines = []
    if overdue:
        lines.append("**Past its due date and not turned in:**")
        lines.append("")
        for work in overdue:
            lines.append(
                f"- {work.get('title', '')} -- {work.get('course', '')}, "
                f"was due {_nice_date(work.get('due', ''))}"
            )
        lines.append("")
    if quiet:
        lines.append(
            "**Past its due date; the submission status could not be verified "
            "from the available Classroom data:**"
        )
        lines.append("")
        for work in quiet:
            lines.append(
                f"- {work.get('title', '')} -- {work.get('course', '')}, "
                f"was due {_nice_date(work.get('due', ''))} -- and the "
                "the submission status could not be verified from the available Classroom data"
            )
        lines.append("")
    if waiting:
        lines.append("**Still to turn in:**")
        lines.append("")
        for work in waiting:
            lines.append(
                f"- {work.get('title', '')} -- {work.get('course', '')}, "
                f"due {_nice_date(work.get('due', ''))}"
            )
    if links:
        lines.append("")
        lines.append("**Sheets and meetings that arrived in your groups:**")
        lines.append("")
        lines.extend(links)
    if files:
        lines.append("")
        lines.append("**Files that arrived on your phone:**")
        lines.append("")
        lines.extend(files)
    if messages:
        lines.append("")
        lines.append("**The newest messages in your groups:**")
        lines.append("")
        lines.extend(messages)
    unread = _unread_total(records)
    if unread:
        lines.append("")
        lines.append(
            f"{unread} message(s) in your WhatsApp groups are still unread."
        )
    return CommandResult(
        "What you have missed",
        "\n".join(lines).strip(),
        source="Google Classroom and WhatsApp",
    )


def _due(records: Records, phrase: str = "") -> CommandResult:
    today = _today()
    soon = []
    for work in _every_assignment(records.courses):
        date = as_date(work.get("due", ""))
        if date is None or _is_turned_in(work) or _is_given(work):
            continue
        if today <= date <= today + datetime.timedelta(days=7):
            soon.append((date, work))
    soon.sort(key=lambda pair: pair[0])
    exams = _the_exams_next(records, today, datetime.timedelta(days=7))
    if not soon and not exams:
        return CommandResult(
            "Due this week",
            _not_connected(records, "Google Classroom")
            or "Nothing is due in the next seven days.",
            source="Google Classroom",
        )
    lines = [
        f"- {work.get('title', '')} -- {work.get('course', '')}, "
        f"due {_nice_date(work.get('due', ''))}"
        for _, work in soon
    ]
    for exam in exams:
        lines.append("- " + _an_exam_line(exam))
    what = "These are due in the next seven days:" if soon else (
        "These are due in the next seven days:"
    )
    return CommandResult(
        "Due this week",
        what + "\n\n" + "\n".join(lines),
        source="Google Classroom and the register",
    )


def _the_exams_next(
    records: Records, today: datetime.date, window: datetime.timedelta
) -> list[dict[str, Any]]:
    """The student's own exams that fall inside the next few days.

    An exam is in the student's own register and not in the classroom,
    so the register is read for it.  The date is the university's own
    spelling -- "18 Dec, 26" -- and it is read the way the classroom's
    dates are read, so that a work that is due and an exam that is on
    are told about in the same sentence.
    """

    found: list[dict[str, Any]] = []
    for exam in records.exams or []:
        when = as_date(str(exam.get("date") or ""))
        if when is None or not (today <= when <= today + window):
            continue
        found.append(dict(exam, _when=when))
    found.sort(key=lambda exam: (exam["_when"], str(exam.get("start") or "")))
    return found


def _an_exam_line(exam: dict[str, Any]) -> str:
    """One exam, in one line, the way a student would say it."""

    course = str(exam.get("code") or "")
    section = str(exam.get("section") or "")
    name = course + ("-" + section if section else "")
    parts = [_nice_date(str(exam.get("date") or ""))]
    clock = str(exam.get("start") or "")
    if clock:
        end = str(exam.get("end") or "")
        parts.append(clock + (" - " + end if end else ""))
    room = str(exam.get("room") or "")
    if room:
        parts.append("room " + room)
    campus = str(exam.get("campus") or "")
    if campus:
        parts.append(campus)
    return f"{name} exam -- " + ", ".join(part for part in parts if part)


#: The course code as a student writes it: "CSE401", "cse 401",
#: "CSE-401", "CSE403-17".
#:
#: The letters are **three** and the number is three, because that is
#: how the university writes a course: CSE, MAT, PHY, EEE, ENG, ACC.
#: The letters were two to five once, and "everything about 401" was
#: read as the course ABOUT401 -- a number with a word in front of it
#: is not a course, and an ordinary word is not a course either.
_COURSE_CODE = re.compile(
    r"(?<![A-Za-z])([A-Za-z]{3})\s*[-\.]?\s*(\d{3})"
    r"(?:\s*[-\.]\s*(\d{1,2}))?(?![0-9])"
)


def the_course_in(text: str) -> str:
    """The course a line of text is about.

    "give me everything about cse401" -> "CSE401"
    "everything about CSE403-17"    -> "CSE403-17"

    The section is kept when the student wrote it, because "CSE403" and
    "CSE403-17" are two different runs of the same course and a student
    who names the section means that one.
    """

    for match in _COURSE_CODE.finditer(str(text or "")):
        letters = match.group(1)
        # "the 401 room" is a room and not a course, and the ordinary
        # words of a sentence are not the letters of a course code.
        if letters.lower() in _STOPWORDS:
            continue
        code = letters.upper() + match.group(2)
        section = match.group(3)
        if section:
            code += "-" + section
        return code
    return ""


def _the_base_of(code: str) -> str:
    """The course without its section: "CSE403-17" -> "CSE403"."""

    return str(code or "").split("-")[0].strip().upper()


def _talks_about(text: str, code: str) -> bool:
    """Does a piece of text talk about this course?

    A student writes the code in many ways -- "CSE401", "CSE 401",
    "CSE-401" -- and a message in a group is written by a person and
    not by a form.
    """

    base = _the_base_of(code)
    letters = "".join(letter for letter in base if letter.isalpha())
    digits = "".join(digit for digit in base if digit.isdigit())
    if not letters or not digits:
        return False
    pattern = re.escape(letters) + r"\s*[-\.]?\s*" + re.escape(digits)
    return bool(re.search(pattern, str(text or ""), re.IGNORECASE))


def _the_courses_they_are_in(records: Records) -> str:
    """The courses the student is in, as a list they can pick from."""

    names: list[str] = []
    for row in records.registered:
        code = str(row.get("code") or "").strip()
        if not code:
            continue
        section = str(row.get("section") or "").strip()
        title = str(row.get("title") or "").strip()
        line = code + ("-" + section if section else "")
        if title:
            line += " -- " + title
        names.append(line)
    if not names:
        for course in records.courses:
            name = str(course.get("name") or "").strip()
            if name:
                names.append(name)
    if not names:
        return "There is no course in this account yet."
    return "You are in:\n\n" + "\n".join("- " + name for name in names)


def _they_have(records: Records, base: str) -> bool:
    """Is this course one of the student's own?

    The register, the classroom and the exam schedule each name the
    courses of theirs, and the results name the ones they have finished.
    A course that is in none of them is not a course they have.
    """

    codes: list[str] = []
    for row in records.registered:
        codes.append(str(row.get("code") or ""))
    for row in records.results:
        codes.append(str(row.get("code") or ""))
    for exam in records.exams:
        codes.append(str(exam.get("code") or ""))
    for course in records.courses:
        codes.append(the_course_in(str(course.get("name") or "")))
    for code in codes:
        if code and _the_base_of(code) == base:
            return True
    return False


def _which_course(records: Records) -> CommandResult:
    """Which course?  The list of the ones the student is in."""

    return CommandResult(
        "Everything about a course",
        "Which course?  Say it the way you write it -- \"everything about "
        "CSE401\" -- and I will gather everything there is about it.\n\n"
        + _the_courses_they_are_in(records),
        source="your own record",
    )


def _everything(records: Records, phrase: str = "") -> CommandResult:
    """Everything known about one course.

    The student asked for everything about a course, so everything is
    gathered from every place their own record holds it: the
    classroom, the register, the exam schedule, the messages of their
    groups and the files that arrived on their phone.

    A place that has nothing is **named** as empty rather than left
    out.  A student who is told that no message mentions the course
    knows that the groups were read; a student who is told nothing does
    not.
    """

    code = the_course_in(phrase)
    if not code:
        return _which_course(records)

    base = _the_base_of(code)
    wanted = code.split("-")[1] if "-" in code else ""

    # The course is **looked for in the student's own record**, and not
    # assumed from the line.  A code that is not one of their courses is
    # not a course they have, and the honest answer is the list of the
    # ones they do have.
    if not _they_have(records, base):
        return CommandResult(
            "Everything about " + code,
            "I do not have %s in this account -- it is not one of your "
            "courses.\n\n%s" % (code, _the_courses_they_are_in(records)),
            source="your own record",
        )

    def _is_it(name: str) -> bool:
        """Is this the course the student asked about?"""

        found = the_course_in(name)
        if not found or _the_base_of(found) != base:
            return False
        if wanted:
            return found.split("-")[-1] == wanted
        return True

    courses = [
        course
        for course in records.courses
        if _is_it(str(course.get("name") or ""))
    ]
    registered = [
        row for row in records.registered if _is_it(str(row.get("code") or ""))
    ]
    schedule = [row for row in records.schedule if _is_it(str(row.get("code") or ""))]
    results = [row for row in records.results if _is_it(str(row.get("code") or ""))]
    exams = [exam for exam in records.exams if _is_it(str(exam.get("code") or ""))]
    works = [
        work
        for work in _every_assignment(records.courses)
        if _is_it(str(work.get("course") or ""))
    ]
    messages = [
        message
        for message in records.messages
        if _talks_about(str(message.get("text") or ""), code)
    ]
    files = [
        item
        for item in records.media
        if _talks_about(str(item.get("name") or ""), code)
    ]

    if not (
        courses
        or registered
        or schedule
        or results
        or exams
        or works
        or messages
        or files
    ):
        return CommandResult(
            "Everything about " + code,
            "I have nothing about %s in this account -- no work, no exam, "
            "no mark, no message and no file that names it.\n\n%s"
            % (code, _the_courses_they_are_in(records)),
            source="your own record",
        )

    sections: list[tuple[str, list[str]]] = []

    # -- the course itself --
    #
    # The register says what the course **is** -- the title, the
    # section, the credit, the faculty -- and the classroom says where
    # it **is**.  They are the same course, so they are one line and not
    # two.
    course_lines: list[str] = []
    told: set[int] = set()
    for row in registered:
        section = str(row.get("section") or "").strip()
        title = str(row.get("title") or "").strip()
        name = str(row.get("code") or code) + ("-" + section if section else "")
        if title:
            name += " -- " + title
        parts = [name]
        credit = str(row.get("credit") or "").strip()
        if credit:
            parts.append(credit + " credits")
        faculty = str(row.get("faculty") or "").strip()
        if faculty:
            parts.append("taught by " + faculty)
        term = str(row.get("term") or "").strip()
        if term:
            parts.append("(" + term + ")")
        line = "- " + ", ".join(parts)
        for course in courses:
            if not _is_it(str(course.get("name") or "")):
                continue
            told.add(id(course))
            link = classroom_url(str(course.get("id") or ""))
            if link:
                line += " -- [open the classroom](" + link + ")"
            break
        course_lines.append(line)
    for course in courses:
        if id(course) in told:
            continue
        name = str(course.get("name") or "").strip()
        if not name:
            continue
        line = "- " + name
        teacher = str(course.get("teacher") or "").strip()
        if teacher:
            line += " -- " + teacher
        link = classroom_url(str(course.get("id") or ""))
        if link:
            line += " -- [open the classroom](" + link + ")"
        course_lines.append(line)
    if course_lines:
        sections.append(("The course", course_lines))

    # -- the work --
    work_lines = []
    for work in sorted(works, key=lambda one: str(one.get("due") or "9999")):
        line = "- **" + str(work.get("title", "")) + "** -- due "
        line += _nice_date(str(work.get("due", "")))
        line += " -- " + state_in_words(work)
        if work.get("link"):
            line += " -- [open it](%s)" % work["link"]
        work_lines.append(line)
    if work_lines:
        sections.append(("The work", work_lines))

    # -- when the classes meet --
    class_lines = []
    for row in schedule:
        parts = [str(row.get("day") or "").strip()]
        start = str(row.get("start") or "").strip()
        end = str(row.get("end") or "").strip()
        if start:
            parts.append(start + (" - " + end if end else ""))
        room = str(row.get("room") or "").strip()
        if room:
            parts.append("room " + room)
        campus = str(row.get("campus") or "").strip()
        if campus:
            parts.append(campus)
        line = "- " + ", ".join(part for part in parts if part)
        if line.strip() != "-":
            class_lines.append(line)
    if class_lines:
        sections.append(("When the classes meet", class_lines))

    # -- the exam --
    exam_lines = ["- " + _an_exam_line(exam) for exam in exams]
    if exam_lines:
        sections.append(("The exam", exam_lines))

    # -- the result --
    result_lines = []
    for row in results:
        parts = []
        term = str(row.get("term") or "").strip()
        if term:
            parts.append(term)
        grade = str(row.get("grade") or "").strip()
        if grade:
            parts.append("grade " + grade)
        title = str(row.get("title") or "").strip()
        if title:
            parts.append(title)
        if parts:
            result_lines.append("- " + ", ".join(parts))
    if result_lines:
        sections.append(("Your result", result_lines))

    # -- the messages --
    message_lines = []
    for message in messages[:8]:
        group = str(message.get("group") or "").strip()
        who = _sender_name_of(message)
        # The time is read the way every other time is read: "30 Nov,
        # 13:49", and not the form the phone gives it in.
        stamp = _when(str(message.get("timestamp") or ""))
        text = " ".join(str(message.get("text") or "").split())
        line = "- " + (group or "a group")
        if who:
            line += " -- " + who
        if stamp:
            line += " (" + stamp + ")"
        line += ": " + text[:200]
        message_lines.append(line)
    if message_lines:
        sections.append(("What your groups said about it", message_lines))

    # -- the files --
    file_lines = []
    for item in files:
        name = str(item.get("name") or "").strip()
        kind = str(item.get("kind") or "").strip()
        size = int(item.get("size") or 0)
        line = "- **" + name + "**"
        if kind:
            line += " -- " + kind
        if size:
            line += " -- %d KB" % max(1, size // 1024)
        line += " -- ask me what is in it"
        file_lines.append(line)
    if file_lines:
        sections.append(("The files that arrived about it", file_lines))

    body: list[str] = []
    for name, lines in sections:
        body.append("**" + name + "**")
        body.append("")
        body.extend(lines)
        body.append("")

    where = []
    if works:
        where.append("Google Classroom")
    if registered or schedule or results or exams:
        where.append("your register")
    if messages:
        where.append("your groups")
    if files:
        where.append("the files on your phone")

    return CommandResult(
        "Everything about " + code,
        "\n".join(body).strip(),
        source=", ".join(where) if where else "your own record",
    )




def _submitted(records: Records, phrase: str = "") -> CommandResult:
    works = [
        work
        for work in _every_assignment(records.courses)
        if _is_turned_in(work) or _is_given(work)
    ]
    if not works:
        return CommandResult(
            "What you have turned in",
            _not_connected(records, "Google Classroom")
            or "Nothing has been turned in yet.",
            source="Google Classroom",
        )
    lines = [
        f"- {work.get('title', '')} -- {work.get('course', '')}, "
        f"{'graded' if _is_given(work) else 'turned in'}"
        for work in works
    ]
    return CommandResult(
        "What you have turned in",
        "\n".join(lines),
        source="Google Classroom",
    )


def _classes(records: Records, phrase: str = "") -> CommandResult:
    events = records.events
    if not events:
        return CommandResult(
            "Your next classes",
            _not_connected(records, "Google Calendar")
            or "Nothing is on your calendar at the moment.",
            source="Google Calendar",
        )
    lines = []
    for event in events[:10]:
        start = str(event.get("start", ""))
        when = start.replace("T", " ").replace("Z", " UTC")
        line = f"- **{event.get('title', '')}** -- {when}"
        if event.get("location"):
            line += f" -- {event['location']}"
        if event.get("meet_link"):
            line += f" -- {event['meet_link']}"
        lines.append(line)
    return CommandResult(
        "Your next classes",
        "Here is what is next on your calendar:\n\n" + "\n".join(lines),
        source="Google Calendar",
    )


def _unread_total(records: Records) -> int:
    total = 0
    for group in records.groups:
        try:
            total += int(group.get("unread") or 0)
        except (TypeError, ValueError):
            continue
    return total


def _messages(records: Records, phrase: str = "") -> CommandResult:
    """The WhatsApp groups, the unread counts, and the newest messages.

    This is the "how much have I missed" question for the phone: the
    count the phone keeps, and the messages themselves.
    """

    groups = [group for group in records.groups if str(group.get("name") or "").strip()]
    messages = [
        message
        for message in records.messages
        if str(message.get("group") or "").strip()
    ]
    if not groups and not messages:
        return CommandResult(
            "Your WhatsApp groups",
            _not_connected(records, "WhatsApp")
            or "No WhatsApp group is linked to this account yet, so there are "
            "no group messages to show.",
            source="WhatsApp",
        )

    ordered = sorted(
        messages, key=lambda message: str(message.get("timestamp") or ""), reverse=True
    )
    unread = _unread_total(records)

    lines: list[str] = []
    if groups:
        lines.append("**Your groups:**")
        lines.append("")
        for group in groups:
            name = str(group.get("name") or "").strip()
            count = int(group.get("unread") or 0)
            members = group.get("participants")
            line = f"- {name}"
            if members:
                line += f" -- {members} members"
            if count:
                line += f" -- **{count} unread**"
            lines.append(line)
        lines.append("")
    if ordered:
        lines.append("**The newest messages:**")
        lines.append("")
        for message in ordered[:15]:
            group = str(message.get("group") or "").strip()
            who = _sender_name_of(message)
            stamp = str(message.get("timestamp") or "")
            text = str(message.get("text") or "").strip()
            line = f"- {group} -- {who}"
            if stamp:
                line += f" ({stamp})"
            line += f": {text}"
            lines.append(line)
    else:
        lines.append("No message has arrived from your groups yet.")

    header = f"{len(groups)} group(s)"
    if unread:
        header += f", {unread} unread"
    return CommandResult(
        "Your WhatsApp groups",
        header + "\n\n" + "\n".join(lines).strip(),
        source="WhatsApp",
    )


# ----------------------------------------------------------------------
# The CGPA
# ----------------------------------------------------------------------


#: The fields a course record may carry for the student's own mark on an
#: assignment.  Google Classroom calls the mark the *assigned grade*, and
#: the connector keeps it under ``assigned``; a record may also carry it
#: as a plain ``score``.  Both are read, because the record is written
#: by the reader of the connector and not by this file.
_MARK_FIELDS = ("score", "assigned", "assigned_grade", "mark", "marks", "grade")

#: The fields the same record may carry for the maximum marks of an
#: assignment.  The connector keeps the Classroom ``maxPoints`` under
#: ``max_points``.
_MAX_FIELDS = ("max_points", "max_marks", "maximum", "max", "points_possible")


def _number(value: Any) -> float | None:
    """A number as a record carries it, or ``None`` when it is not one.

    A mark written as a string of digits is a number -- a record is
    written by hand as often as by code -- but a letter grade, an empty
    string and a missing field are not numbers, and a mark that is not a
    number is no mark at all.
    """

    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value or "").strip()
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def _first_number(record: dict[str, Any], fields: tuple[str, ...]) -> float | None:
    """The first of these fields that holds a number."""

    for name in fields:
        number = _number(record.get(name))
        if number is not None:
            return number
    return None


def _course_gpa(course: dict[str, Any]) -> tuple[float | None, int, int]:
    """A course's own GPA, and the counts of what was left out of it.

    The GPA of a course is the mean of its graded assignments, each one
    put on a 0-100 scale by its own maximum marks: an assignment marked
    out of 10 and one marked out of 20 have to count the same.

    An assignment with no mark has not been graded yet, and an
    assignment whose maximum is missing or zero cannot be put on any
    scale.  Both are counted and left out, because a mark that is not
    there is not a mark of zero -- a course whose work has not been
    graded yet has no GPA, and is not a course that failed.
    """

    total = 0.0
    counted = 0
    without_mark = 0
    without_max = 0
    for work in course.get("assignments") or []:
        if not is_assignment(work):
            continue
        mark = _first_number(work, _MARK_FIELDS)
        if mark is None:
            without_mark += 1
            continue
        maximum = _first_number(work, _MAX_FIELDS)
        if maximum is None or maximum <= 0:
            without_max += 1
            continue
        total += (mark / maximum) * 100.0
        counted += 1
    if not counted:
        return None, without_mark, without_max
    return total / counted, without_mark, without_max


def _has_digit(word: str) -> bool:
    """Does this word carry a number in it, the way a course code does?"""

    return any(character.isdigit() for character in word)


def _credits_of(records: Records, name: str) -> float | None:
    """The credit hours of a course, or ``None`` when they are unknown.

    The credit distribution is the university's own, and it is keyed by
    the name of the course.  A classroom course is often named after its
    code ("CSE401 Software Engineering") while the distribution is keyed
    by the code alone, so a key that names the same course is accepted
    as well -- but only when it carries a digit, the way a course code
    does, and only when exactly one key matches.  Two candidates are two
    guesses, and a guess is not a credit.
    """

    wanted = str(name or "").strip().lower()
    if not wanted:
        return None
    for key, value in records.credits.items():
        if str(key).strip().lower() == wanted:
            number = _number(value)
            return number if number and number > 0 else None
    words = {word for word in re.split(r"[^a-z0-9]+", wanted) if word}
    matches = []
    for key, value in records.credits.items():
        key_text = str(key).strip().lower()
        key_words = {word for word in re.split(r"[^a-z0-9]+", key_text) if word}
        if not key_words or not any(_has_digit(word) for word in key_words):
            continue
        if key_words <= words:
            matches.append(value)
    if len(matches) != 1:
        return None
    number = _number(matches[0])
    return number if number and number > 0 else None


def _cgpa(records: Records, phrase: str = "") -> CommandResult:
    """The student's CGPA, worked out from the marks in their classroom.

    The number is a credit-weighted mean of the course GPAs: every
    course's GPA goes in with the weight of its credit hours, and the
    total is divided by the total of the credits.

    Two things are said plainly rather than left for the student to
    work out.  A course whose credit hours are not known is left out of
    the weighting *and named*, because a course with no credits and a
    course whose credits are unknown are different things.  And a course
    with no graded work is not a course with a zero in it: it is listed
    as having no marks yet, and it is not counted.
    """

    courses = records.courses
    if not courses:
        return CommandResult(
            "Your CGPA",
            _not_connected(records, "Google Classroom")
            or "No classroom is connected to this account yet, so there are no "
            "marks to work a CGPA out from.\n\nConnect Google Classroom in "
            "your account and PUPA can calculate it from your grades.",
            source="Google Classroom",
        )

    lines: list[str] = []
    weighted: list[tuple[str, float, float]] = []
    plain: list[tuple[str, float]] = []
    unknown_credits: list[str] = []
    without_marks: list[str] = []
    skipped_marks = 0
    skipped_max = 0

    for course in courses:
        name = str(course.get("name") or "").strip() or "(a course with no name)"
        gpa, no_mark, no_max = _course_gpa(course)
        skipped_marks += no_mark
        skipped_max += no_max
        if gpa is None:
            without_marks.append(name)
            lines.append(f"- **{name}** -- no marks yet -- not counted")
            continue
        # The course GPA is rounded before it is weighted, so that the
        # working the student is shown adds up to the number they are
        # given.  A line that does not add up is worse than a line that
        # is a hair off.
        gpa = round(gpa, 2)
        credits = _credits_of(records, name)
        if credits is None:
            unknown_credits.append(name)
            plain.append((name, gpa))
            lines.append(
                f"- **{name}** -- credits not known -- GPA {gpa:.2f} "
                "-- left out of the weighting"
            )
            continue
        weighted.append((name, credits, gpa))
        lines.append(f"- **{name}** -- {credits:.2f} credits -- GPA {gpa:.2f}")

    if weighted:
        weight = sum(credits for _, credits, _ in weighted)
        value = round(sum(credits * gpa for _, credits, gpa in weighted) / weight, 2)
        headline = f"**Your CGPA is {value:.2f}**"
        explanation = (
            "This is the credit-weighted mean of your course GPAs on a 0-100 "
            "scale.  Here is where the number came from:"
        )
        terms = " + ".join(f"{credits:.2f} x {gpa:.2f}" for _, credits, gpa in weighted)
        working = f"Weighted total: ({terms}) / {weight:.2f} = {value:.2f}"
    elif plain:
        value = round(sum(gpa for _, gpa in plain) / len(plain), 2)
        headline = f"**Your average grade is {value:.2f}**"
        explanation = (
            "This is **not** a CGPA: the credit hours of your courses are not "
            "known, so this is an unweighted average of your course GPAs on a "
            "0-100 scale.  Here is where the number came from:"
        )
        terms = " + ".join(f"{gpa:.2f}" for _, gpa in plain)
        working = f"Unweighted total: ({terms}) / {len(plain)} = {value:.2f}"
    else:
        value = None
        headline = "**No CGPA yet**"
        explanation = (
            "None of your courses has a graded assignment yet, so there is "
            "nothing to average.  Here is what your classrooms hold:"
        )
        working = ""

    parts = [headline, "", explanation, ""]
    parts.extend(lines)
    if skipped_marks or skipped_max:
        parts.append("")
        parts.append(
            f"{skipped_marks} assignment(s) had no mark yet and {skipped_max} "
            "had no maximum marks; those were left out of the average."
        )
    if working:
        parts.append("")
        parts.append(working)

    notes: list[str] = []
    for name in unknown_credits:
        notes.append(
            f"{name}: the credit hours of this course are not known, so it is "
            "left out of the weighting."
        )
    for name in without_marks:
        notes.append(
            f"{name}: no graded assignment yet, so the course is not counted."
        )

    link = ""
    for course in courses:
        link = str(course.get("link") or "")
        if link:
            break

    return CommandResult(
        "Your CGPA",
        "\n".join(parts).strip(),
        source="Google Classroom",
        link=link,
        notes=notes,
    )


def _profile(records: Records, phrase: str = "") -> CommandResult:
    """What PUPA knows about the student.

    It is the student's own facts and nothing else.  When there are none
    yet it says so, because a profile that is empty and a profile that
    has been cleared must not look the same.
    """

    facts = records.profile
    if not facts:
        return CommandResult(
            "What I know about you",
            "I do not know anything about you yet.\n\n"
            "Tell me — \"remember my name is Rasel\" — and I will keep it with "
            "your account, and use it from then on.",
        )
    lines = []
    for fact in facts:
        key = str(fact.get("key", "") or "")
        value = str(fact.get("value", "") or "")
        if not key or not value:
            continue
        lines.append(f"- your **{key}** is {value}")
    if not lines:
        return CommandResult(
            "What I know about you",
            "I do not know anything about you yet.",
        )
    return CommandResult(
        "What I know about you",
        "These are the things you have told me about yourself:\n\n" + "\n".join(lines),
    )


def _reminders(records: Records, phrase: str = "") -> CommandResult:
    """The reminders the student has set.

    Only the ones that have not been said yet are listed: a reminder
    that has already rung is not waiting for anything.
    """

    waiting = [item for item in records.reminders if not item.get("done")]
    if not waiting:
        return CommandResult(
            "Your reminders",
            "You have no reminders waiting.\n\n"
            "Tell me \"remind me to submit the ENG 105 assignment tomorrow at 11\" "
            "and I will keep it, and tell you when it is time.",
        )
    lines = []
    for item in waiting:
        text = str(item.get("text", "") or "")
        when = _moment(item.get("at", 0))
        lines.append(f"- **{text}** — {when}")
    return CommandResult(
        "Your reminders",
        "These are the reminders you have set:\n\n" + "\n".join(lines),
    )


def _important(records: Records, phrase: str = "") -> CommandResult:
    """The things worth the student's attention.

    Every line says **why** it is there, because a student told that
    something matters is entitled to ask why, and the reason has to be
    the reason that was actually used.
    """

    items = records.important
    if not items:
        return CommandResult(
            "What matters right now",
            "Nothing stands out right now — nothing in your classrooms or your "
            "groups mentions a deadline, an exam or a notice.\n\n"
            "I keep looking, and I will tell you the moment something does.",
        )
    lines = []
    for item in items[:8]:
        title = str(item.get("title", "") or "")
        why = str(item.get("why", "") or "")
        source = str(item.get("source", "") or "")
        head = f"- **{title}**"
        if why:
            head += f" — {why}"
        if source:
            head += f" _(from {source})_"
        lines.append(head)
    more = ""
    if len(items) > 8:
        more = (
            f"\n\n...and {len(items) - 8} more. Say **show all** to see every "
            "one of them."
        )
    return CommandResult(
        "What matters right now",
        "These are the things worth your attention:\n\n" + "\n".join(lines) + more,
    )


def _important_full(records: Records, phrase: str = "") -> CommandResult:
    """Every thing worth the student's attention, with the way to open it.

    The list of eight is a preview.  A student who says "show all" wants
    the whole of it, and every line carries the address of the thing it
    is about -- the classroom page the work is in, or the sheet the
    teacher posted -- because a line the student cannot open is a line
    the student has to go and look for.
    """

    items = records.important
    if not items:
        return _important(records)
    lines = []
    for item in items:
        title = str(item.get("title", "") or "")
        why = str(item.get("why", "") or "")
        source = str(item.get("source", "") or "")
        link = str(item.get("link", "") or "")
        head = f"- **{title}**"
        if why:
            head += f" — {why}"
        if source:
            head += f" _(from {source})_"
        if link:
            head += f" — [open it]({link})"
        lines.append(head)
    return CommandResult(
        "Everything that matters right now",
        f"These are all {len(items)} things worth your attention:\n\n"
        + "\n".join(lines),
        source="Google Classroom and WhatsApp",
    )


def _chats(records: Records, phrase: str = "") -> CommandResult:
    """The conversations the student had before.

    They are kept with the account, so they are still here after the
    service has been restarted, and they are the student's own: no
    endpoint anywhere takes a student id.
    """

    chats = records.chats
    if not chats:
        return CommandResult(
            "Your earlier chats",
            "There are no earlier chats of yours for me to recall yet.",
        )
    lines = []
    for chat in chats[:10]:
        title = str(chat.get("title", "") or "").strip() or "(no title)"
        when = str(chat.get("at", "") or "")
        turns = int(chat.get("turns", 0) or 0)
        word = "turn" if turns == 1 else "turns"
        stamp = when[:16].replace("T", " ")
        lines.append(f"- **{title}** — {turns} {word}, last touched {stamp}")
    more = "" if len(chats) <= 10 else f"\n\n...and {len(chats) - 10} more."
    return CommandResult(
        "Your earlier chats",
        "These are the conversations I have kept for you:\n\n" + "\n".join(lines) + more,
    )


#: The words that carry no meaning when two things are compared.  A
#: student says "remind me about the lab report", and the record says
#: "Lab report 3"; the words that are only there to make a sentence
#: are not part of the name.
_STOPWORDS = {
    "the",
    "a",
    "an",
    "my",
    "me",
    "i",
    "about",
    "please",
    "remind",
    "that",
    "this",
    "it",
    "of",
    "to",
    "and",
    "for",
    "on",
    "my assignment",
}


def _significant_words(text: str) -> set[str]:
    """The words of a phrase that name something."""

    cleaned = re.sub(r"[^a-z0-9 ]+", " ", str(text or "").lower())
    return {word for word in cleaned.split() if word and word not in _STOPWORDS}


def find_deadline(records: Records, phrase: str) -> tuple[str, datetime.date] | None:
    """The deadline a phrase is talking about, if the record knows one.

    "Remind me about the lab report" is a request about something the
    student already has, and the record knows when that something is
    due.  So the time is not guessed at: it is **read out of the
    assignment's own due date**, and the student is told what it is.

    Returns the title of the thing and the day it is due, nearest
    deadline first, or nothing when the phrase names nothing that has a
    deadline.
    """

    words = _significant_words(phrase)
    if not words:
        return None
    found: list[tuple[datetime.date, str]] = []
    for work in _every_assignment(records.courses):
        title = str(work.get("title", "") or "")
        date = as_date(str(work.get("due", "") or ""))
        if not title or date is None:
            continue
        if _is_turned_in(work) or _is_given(work):
            continue
        title_words = _significant_words(title)
        if not title_words:
            continue
        if title_words <= words or (len(words) >= 2 and words <= title_words):
            found.append((date, title))
    if not found:
        return None
    found.sort(key=lambda pair: pair[0])
    return found[0][1], found[0][0]


def _your_day(records: Records, phrase: str = "") -> CommandResult:
    """The day, in one answer.

    One stop means one stop: the classes that are left today, the work
    that is waiting, the reminders that are due, and the things worth
    knowing -- each one from the source it came from.  A section whose
    source could not be read **says so**, so that a thin day is never
    mistaken for an empty one, and an empty list is never read as
    "nothing to do".
    """

    today = _today()
    blocks: list[str] = []

    # -- the classes that are left today
    todays = [
        event
        for event in records.events
        if as_date(str(event.get("start", "") or "")) == today
    ]
    if todays:
        lines = []
        for event in todays[:8]:
            start = str(event.get("start", "") or "")
            clock = start[11:16] if len(start) >= 16 else ""
            line = f"- **{event.get('title', '')}**"
            if clock:
                line += f" -- {clock}"
            if event.get("location"):
                line += f" -- {event['location']}"
            if event.get("meet_link"):
                line += f" -- {event['meet_link']}"
            lines.append(line)
        blocks.append("**Classes left today**\n" + "\n".join(lines))
    elif records.events:
        first = records.events[0]
        start = str(first.get("start", "") or "")
        clock = start[11:16] if len(start) >= 16 else ""
        when = f"{_nice_date(start)}" + (f" at {clock}" if clock else "")
        blocks.append(
            "**Classes left today**\n"
            f"- Nothing else today. Your next class is **{first.get('title', '')}** "
            f"on {when}."
        )
    else:
        missing = _not_connected(records, "Google Calendar")
        if missing:
            blocks.append("**Classes left today**\n- " + missing)

    # -- the work that is waiting
    waiting: list[tuple[datetime.date, dict[str, Any]]] = []
    for work in _every_assignment(records.courses):
        date = as_date(str(work.get("due", "") or ""))
        if date is None or _is_turned_in(work) or _is_given(work):
            continue
        if date <= today:
            waiting.append((date, work))
    waiting.sort(key=lambda pair: (pair[0], str(pair[1].get("title", ""))))
    if waiting:
        lines = []
        for date, work in waiting[:8]:
            course = str(work.get("course", "") or "")
            head = f"- **{work.get('title', '')}**"
            if course:
                head += f" -- {course}"
            head += f" -- due {_nice_date(str(work.get('due', '')))} ({_overdue(date, today)})"
            lines.append(head)
        blocks.append("**Work that is waiting**\n" + "\n".join(lines))
    elif records.courses:
        blocks.append(
            "**Work that is waiting**\n"
            "- Nothing is due today and nothing is late. The next deadline is "
            "in the **Due this week** list."
        )
    else:
        missing = _not_connected(records, "Google Classroom")
        if missing:
            blocks.append("**Work that is waiting**\n- " + missing)

    # -- the reminders that are due
    due_reminders = []
    for item in records.reminders:
        if item.get("done"):
            continue
        at = item.get("at")
        try:
            stamp = float(at or 0)
        except (TypeError, ValueError):
            continue
        if stamp <= 0:
            continue
        moment = datetime.datetime.fromtimestamp(stamp).date()
        if moment <= today:
            due_reminders.append((moment, stamp, str(item.get("text", "") or "")))
    if due_reminders:
        due_reminders.sort(key=lambda item: item[1])
        lines = []
        for moment, stamp, text in due_reminders[:6]:
            clock = datetime.datetime.fromtimestamp(stamp).strftime("%H:%M")
            lines.append(f"- **{text}** -- {_days_off(moment, today)} ({clock})")
        blocks.append("**Reminders**\n" + "\n".join(lines))

    # -- the things worth knowing
    if records.important:
        lines = []
        for item in records.important[:3]:
            title = str(item.get("title", "") or "")
            why = str(item.get("why", "") or "")
            lines.append(f"- **{title}**" + (f" -- {why}" if why else ""))
        blocks.append("**Worth knowing**\n" + "\n".join(lines))

    # -- and the phone
    unread = _unread_total(records)
    if unread:
        blocks.append(
            "**Your phone**\n"
            f"- {unread} unread message" + ("s" if unread != 1 else "") + " in your groups."
        )

    if not blocks:
        return CommandResult(
            "Your day",
            "Nothing is on your record for today -- no classes, no work waiting, "
            "no reminders due and nothing flagged.\n\n"
            "Connect your accounts in the panel and I will keep this answer up to "
            "date, and I will tell you the moment something changes.",
        )

    return CommandResult(
        "Your day",
        f"Here is today, {today.strftime('%d %b %Y')}:\n\n" + "\n\n".join(blocks),
    )


def _plan(records: Records, phrase: str = "") -> CommandResult:
    """A plan for the week, worked out from the deadlines.

    The plan is **made here, in code**, from the due dates the student
    actually has: grouped by the day each thing is due, nearest first,
    with the days left spelled out.  It is not a study advice invented
    by a model -- it is the deadlines, arranged so that the nearest one
    is the first thing on the page.
    """

    today = _today()
    horizon = today + datetime.timedelta(days=7)

    buckets: dict[datetime.date, list[dict[str, Any]]] = {}
    for work in _every_assignment(records.courses):
        date = as_date(str(work.get("due", "") or ""))
        if date is None or _is_turned_in(work) or _is_given(work):
            continue
        if date < today or date > horizon:
            continue
        buckets.setdefault(date, []).append(work)

    if not buckets:
        missing = _not_connected(records, "Google Classroom")
        if missing:
            return CommandResult(
                "A plan for the week",
                missing + "\n\nConnect Google Classroom and I can lay the "
                "deadlines out for you.",
                source="Google Classroom",
            )
        lines = []
        if records.events:
            first = records.events[0]
            start = str(first.get("start", "") or "")
            clock = start[11:16] if len(start) >= 16 else ""
            lines.append(
                f"- Your next class is **{first.get('title', '')}** on "
                f"{_nice_date(start)}" + (f" at {clock}." if clock else ".")
            )
        for item in records.reminders:
            if item.get("done"):
                continue
            lines.append(f"- You asked to be reminded: **{item.get('text', '')}**.")
            break
        if not lines:
            return CommandResult(
                "A plan for the week",
                "Nothing is due in the next seven days, and there is nothing on "
                "your calendar to work towards.\n\n"
                "I will keep looking, and I will tell you the moment there is.",
            )
        return CommandResult(
            "A plan for the week",
            "Nothing is due in the next seven days.\n\n" + "\n".join(lines),
        )

    blocks = []
    total = 0
    for date in sorted(buckets):
        works = buckets[date]
        total += len(works)
        lines = []
        for work in works:
            course = str(work.get("course", "") or "")
            head = f"- **{work.get('title', '')}**"
            if course:
                head += f" -- {course}"
            lines.append(head)
        blocks.append(
            f"**{date.strftime('%a %d %b')}** ({_days_off(date, today)})\n"
            + "\n".join(lines)
        )

    busiest = max(buckets, key=lambda date: len(buckets[date]))
    busiest_count = len(buckets[busiest])
    tail = f"\n\n**{total} thing" + ("s" if total != 1 else "") + " in seven days."
    if busiest_count > 1:
        tail += (
            f" Your heaviest day is {busiest.strftime('%a %d %b')} "
            f"with {busiest_count}."
        )
    return CommandResult(
        "A plan for the week",
        "Here is your week, nearest deadline first:\n\n"
        + "\n\n".join(blocks)
        + tail
        + "\n\nWant me to keep a reminder for the nearest one? Say "
        "\"remind me about the "
        + str(buckets[sorted(buckets)[0]][0].get("title", "first thing"))
        + "\".",
        source="Google Classroom",
    )


def _moment(value: Any) -> str:
    """A moment as a student reads it."""

    try:
        stamp = float(value or 0)
    except (TypeError, ValueError):
        return "no time"
    if stamp <= 0:
        return "no time"
    return datetime.datetime.fromtimestamp(stamp).strftime("%d %b %Y, %H:%M")


def _help(records: Records, phrase: str = "") -> CommandResult:
    """The overview: what this is, and everything that can be asked of it.

    It is written here rather than by a model because a help text that
    changes every time it is asked is not a help text.
    """

    lines = [
        "**What this is.** An assistant for Presidency University that runs on "
        "your own machine. It answers from the university's own documents, and "
        "once you sign in, from your own record as well: your SIMS register, "
        "your Google Classroom, your calendar and your WhatsApp groups. Every "
        "answer names the source it came from.",
        "",
        "**Asking questions.**",
        "- Any wording reaches the same answer: \"fee\", \"how much is the CSE "
        "fee\" and \"what does the department charge\" are one question.",
        "- Bangla works. Ask in Bangla and you are answered in Bangla.",
        "- Typos are repaired from the corpus's own vocabulary.",
        "- A follow-up keeps the thread: \"what about the hostel?\" means the "
        "hostel, in the conversation you were already having.",
        "- Name a course by its code -- \"ENG 105\" -- and the answer is about "
        "**your** section of it, not somebody else's.",
        "",
        "**The commands** (the chips above the composer). These are not "
        "questions: they read your own connected accounts and write the answer "
        "in code.",
        "- **Today** -- your classes, your work, your reminders and what matters, "
        "in one answer. This is the one to start with.",
        "- **Plan** -- your week laid out by deadline, nearest first, with the "
        "heaviest day named.",
        "- **Classrooms** -- the classrooms linked to your account.",
        "- **Assignments** -- every assignment, with its due date and its state.",
        "- **Missed** -- what is past its due date and not turned in.",
        "- **Due this week** -- what is due in the next seven days.",
        "- **Turned in** -- what you have already handed in.",
        "- **CGPA** -- your CGPA, worked out from the marks in your classrooms "
        "and the credit hours in your register.  A course whose credit hours "
        "are not known is left out of the weighting and named, rather than "
        "counted as a zero.",
        "- **Next classes** -- what is next on your calendar.",
        "- **Messages** -- your WhatsApp groups, the unread counts, the newest "
        "messages.",
        "- **About me** -- the things you have told PUPA about yourself.",
        "- **Reminders** -- the reminders you have asked her to keep.",
        "- **Important** -- the things worth your attention, and why each one "
        "is there.",
        "- **Earlier chats** -- the conversations she has kept for you.",
        "",
        "**Reminders.** Tell her when: \"remind me to submit the ENG 105 "
        "assignment tomorrow at 11\", or \"remind me in two hours to call "
        "home\".  She keeps it with your account, and tells you when it is "
        "time -- once, not every minute.",
        "",
        "**Her memory of you.** \"remember my name is Rasel\", \"remember I am "
        "in semester 5\" -- she keeps what you tell her, and says what she "
        "knows when you ask.  \"forget my semester\" takes it back.",
        "",
        "**What matters.** She reads your classrooms and your groups all day, "
        "and she triages them: a deadline, an exam, a notice, a file somebody "
        "sent.  Each thing she names comes with the reason it was named.",
        "",
        "**Your own words.** Teach her a shorthand once and it keeps working: "
        "\"remember that hw means homework\", and from then on \"hw due\" is "
        "read as \"homework due\".  She learns it per account, and it can be "
        "forgotten again.",
        "",
        "**When a command goes wrong.** If what you typed is close to one of "
        "the commands but not quite, she says which one she thinks you meant "
        "and gives you a button to press.",
        "",
        "**Talking to PUPA.** `@pupa help`, `@pupa dance`, `@pupa sit`, `@pupa "
        "sleep`, `@pupa jump`, `@pupa wave`, `@pupa come here`, and `@pupa "
        "what have I missed` -- which is the real thing, because she hands it "
        "to the assistant.",
        "",
        "**What she will not do.** She does not answer about *other* "
        "universities, and she does not answer about the world in general -- "
        "she is for this one university. When the university's own documents "
        "do not answer a question about it, she goes to the open web, says "
        "which page the answer came from, and keeps the page so you can see "
        "it for yourself (`what did you look up`).",
        "",
        "**What she learns.** Documents you give her and pages she fetches are "
        "indexed straight away, and your corrections are learned too: tell her "
        "she has the answer wrong and the correction is written into the "
        "corpus. PUPA tells you when she has read something new, and what she "
        "has read it from.",
    ]
    return CommandResult(
        "How to use this",
        "\n".join(lines),
        source="",
    )


def _looked_up(records: Records, phrase: str = "") -> CommandResult:
    """The pages PUPA went to the web for.

    A question the university's own documents do not answer is answered
    from the open web, and the page it was answered from is kept.  This is
    the list of them, so the student can see what was looked up, when it
    was read, and go to the page themselves.

    The date is in the list because a page read last week is not a page
    read today, and the student is the one who has to know which one they
    are being given.
    """

    notes = records.web_notes
    if not notes:
        return CommandResult(
            "What she looked up",
            "I have not looked anything up on the web for this account yet.\n\n"
            "When the university's own documents do not answer a question, I go "
            "to the open web, say which page the answer came from, and keep the "
            "page so you can see it for yourself.",
            source="the open web",
        )
    lines = []
    for note in notes:
        question = str(note.get("question") or "").strip()
        title = str(note.get("title") or "").strip()
        url = str(note.get("url") or "").strip()
        when = str(note.get("at") or "").strip()[:10]
        line = f"- **{question}**" if question else "-"
        if title:
            line += f" -- {title}"
        if url:
            line += f" -- [open the page]({url})"
        if when:
            line += f" -- read on {when}"
        lines.append(line)
    return CommandResult(
        "What she looked up",
        f"I looked up {len(notes)} page(s) on the web for this account:\n\n"
        + "\n".join(lines),
        source="the open web",
    )


@dataclass
class Command:
    """One tool the student can trigger."""

    name: str
    title: str
    #: What the chip on the panel says.
    button: str
    #: What the student may type to trigger it.
    phrases: tuple[str, ...]
    #: What it does, in one line, for the panel.
    description: str
    run: Callable[..., CommandResult]
    #: What the answer is when the student asks for the whole of it --
    #: "show all", or a pushback on an answer that was cut short.  A
    #: command that shows everything already has no need of one.
    full: Callable[[Records], CommandResult] | None = None
    #: True when the command needs no account of the student's own.
    #: The help text is one of these: it describes what the assistant
    #: can do, and that is true whether anybody is signed in or not.
    public: bool = False
    #: True when the command is asked **about** something: "everything
    #: about CSE401".  Such a command is given the line the student
    #: typed, so that it can pull the subject out of it -- and the page
    #: knows that a line with a subject in it is this command and not a
    #: question for the assistant.
    takes_subject: bool = False


COMMANDS: tuple[Command, ...] = (
    Command(
        name="today",
        title="Your day",
        button="Today",
        phrases=(
            "today",
            "my day",
            "what is on today",
            "what's on today",
            "what is happening today",
            "what do i have today",
            "whats on today",
            "today's classes",
            "todays classes",
            "schedule for today",
            "my schedule today",
        ),
        description="Your classes, your work, your reminders and what matters, in one answer.",
        run=_your_day,
    ),
    Command(
        name="plan",
        title="A plan for the week",
        button="Plan",
        phrases=(
            "plan",
            "my plan",
            "plan my week",
            "weekly plan",
            "study plan",
            "plan for the week",
            "what should i do this week",
            "what should i do",
            "help me plan",
            "organise my week",
            "organize my week",
        ),
        description="Your week, laid out by deadline, nearest first.",
        run=_plan,
    ),
    Command(
        name="help",
        title="How to use this",
        button="Help",
        phrases=(
            "help",
            "how do i use this",
            "what can you do",
            "what can i ask",
            "who are you",
            "commands",
            "overview",
        ),
        description="What this is, and everything you can ask of it.",
        run=_help,
        public=True,
    ),
    Command(
        name="everything",
        title="Everything about a course",
        button="Everything",
        phrases=(
            "everything about",
            "everything on",
            "everything for",
            "everything of",
            "all about",
            "all details about",
            "details about",
            "everything i have about",
            "everything i have on",
            "everything i know about",
            "everything i need to know about",
            "tell me everything about",
            "show me everything about",
            "give me everything about",
            "what do i have for",
            "what do i have about",
            "everything about this course",
            "everything about the course",
            "the whole of",
            "the whole story of",
        ),
        description="Everything there is about one course: the work, the exam, the marks, the messages and the files.",
        run=_everything,
        takes_subject=True,
    ),
    Command(
        name="classrooms",
        title="Your classrooms",
        button="Classrooms",
        phrases=(
            "classrooms",
            "my classrooms",
            "my courses",
            "list my classrooms",
            "which classes am i in",
        ),
        description="The classrooms linked to your account.",
        run=_classrooms,
    ),
    Command(
        name="assignments",
        title="Your assignments",
        button="Assignments",
        phrases=(
            "assignments",
            "my assignments",
            "coursework",
            "what assignments do i have",
            "homework",
        ),
        description="Every assignment, with its due date and its state.",
        run=_assignments,
    ),
    Command(
        name="missing",
        title="What you have missed",
        button="Missed",
        phrases=(
            "what have i missed",
            "what have i missed so far",
            # The title of the command is what the student reads on the
            # chip and what the panel sends as the question, so it is a
            # phrase of the command: "What you have missed" is the same
            # request as "what have I missed".
            "what you have missed",
            "what have you missed",
            "missed",
            "what is missing",
            "what did i not submit",
            "how much have i missed",
        ),
        description="What is past its due date and not turned in.",
        run=_missing,
    ),
    Command(
        name="due",
        title="Due this week",
        button="Due this week",
        phrases=(
            "what is due this week",
            "due this week",
            "what is due soon",
            "upcoming deadlines",
        ),
        description="What is due in the next seven days.",
        run=_due,
    ),
    Command(
        name="submitted",
        title="What you have turned in",
        button="Turned in",
        phrases=(
            "what have i submitted",
            "what have i turned in",
            "my completed assignments",
            "completed assignments",
            "what have i completed",
            "assignments i completed",
            "assignments i have completed",
            "finished assignments",
            "submitted",
            "turned in",
        ),
        description="What you have already handed in.",
        run=_submitted,
    ),
    Command(
        name="classes",
        title="Your next classes",
        button="Next classes",
        phrases=(
            "next classes",
            "my next class",
            "when is my next class",
            "my timetable",
            "what is next",
        ),
        description="What is next on your calendar.",
        run=_classes,
    ),
    Command(
        name="messages",
        title="Your WhatsApp groups",
        button="Messages",
        phrases=(
            "messages",
            "my messages",
            "whatsapp messages",
            "unread messages",
            "what did they say in the group",
            "group messages",
        ),
        description="Your groups, the unread counts and the newest messages.",
        run=_messages,
    ),
    Command(
        name="cgpa",
        title="Your CGPA",
        button="CGPA",
        phrases=(
            "cgpa",
            "my cgpa",
            "calculate my cgpa",
            "what is my cgpa",
            "my grades",
            "gpa",
        ),
        description="Your CGPA, worked out from the marks in your classrooms.",
        run=_cgpa,
    ),
    Command(
        name="profile",
        title="What I know about you",
        button="About me",
        phrases=(
            "about me",
            "what do you know about me",
            "what do you remember about me",
            "what have i told you about me",
            "do you remember me",
            "who am i",
        ),
        description="The things you have told PUPA about yourself.",
        run=_profile,
    ),
    Command(
        name="reminders",
        title="Your reminders",
        button="Reminders",
        phrases=(
            "reminders",
            "my reminders",
            "what reminders do i have",
            "what did i set a reminder for",
        ),
        description="The reminders you have asked PUPA to keep.",
        run=_reminders,
    ),
    Command(
        name="important",
        title="What matters right now",
        button="Important",
        phrases=(
            "what is important",
            "anything important",
            "what should i know",
            "what matters",
            "anything urgent",
            "what is urgent",
        ),
        description="The things worth your attention, and why they are there.",
        run=_important,
        full=_important_full,
    ),
    Command(
        name="chats",
        title="Your earlier chats",
        button="Earlier chats",
        phrases=(
            "earlier chats",
            "my chats",
            "previous chats",
            "what did i ask",
            "what did i ask you",
            "recall",
            "last chat",
        ),
        description="The conversations PUPA has kept for you.",
        run=_chats,
    ),
    Command(
        name="looked_up",
        title="What she looked up",
        button="Looked up",
        phrases=(
            "what did you look up",
            "what did you look up on the web",
            "what have you looked up",
            "web pages you looked up",
            "what did you find on the web",
        ),
        description="The pages you went to the web for, and where they were.",
        run=_looked_up,
    ),
    Command(
        name="show_all",
        title="Everything that matters",
        button="Show all",
        phrases=(
            "show all",
            "show everything",
            "show me all",
            "show me everything",
            "see all",
            "see everything",
            "show the rest",
            "show me the rest",
            "list everything",
            "everything that matters",
        ),
        description="The whole list, and not only the first eight of it.",
        run=_important_full,
    ),
)

def _with_classroom_status(run: Callable[..., CommandResult]) -> Callable[..., CommandResult]:
    """Carry an unavailable/stale Classroom status into every command answer."""

    def wrapped(records: Records, *args: Any, **kwargs: Any) -> CommandResult:
        result = run(records, *args, **kwargs)
        if "Google Classroom" in result.source:
            notice = _classroom_status_notice(records)
            if notice:
                if notice not in result.text:
                    result.text = result.text.rstrip() + "\n\n" + notice
                if notice not in result.notes:
                    result.notes.append(notice)
        return result

    return wrapped


for _command in COMMANDS:
    _command.run = _with_classroom_status(_command.run)
    if _command.full is not None:
        _command.full = _with_classroom_status(_command.full)


BY_NAME = {command.name: command for command in COMMANDS}


def match(text: str) -> Command | None:
    """The command a line of text asks for, if it asks for one.

    A command is triggered by its name or by one of its phrases, with or
    without the name the student gives the assistant in front of it
    ("PUPA, what have I missed?").
    """

    lowered = (text or "").strip().lower()
    if not lowered:
        return None
    # The name in front of the request is dropped: "pupa, ..." is the
    # student addressing the assistant, not a different question.
    lowered = re.sub(r"^\s*(pupa|pupa|ultron|hey|ok|okay|please)\b[:,]?\s*", "", lowered)
    lowered = lowered.rstrip(" .?!")
    for command in COMMANDS:
        if lowered == command.name or lowered in command.phrases:
            return command
    # "what have i missed" with a word in front of it is still the same
    # request, so the phrases are matched as a phrase inside the line.
    for command in COMMANDS:
        for phrase in command.phrases:
            if len(phrase) > 6 and phrase in lowered:
                # A command that is asked **about** something is that
                # command only when the line names the thing it is
                # about: "give me everything about CSE401" is the
                # command, and "give me everything about my assignments"
                # is a question about the assignments.
                if command.takes_subject and not the_course_in(lowered):
                    continue
                return command
    return None


def catalogue() -> list[dict[str, Any]]:
    """The commands, for the interface."""

    return [
        {
            "name": command.name,
            "title": command.title,
            "button": command.button,
            "description": command.description,
            "phrases": list(command.phrases),
            "takes_subject": command.takes_subject,
        }
        for command in COMMANDS
    ]


def notices(
    records: Records,
    previous: dict[str, Any] | None = None,
) -> tuple[list[dict[str, str]], dict[str, Any]]:
    """What is new since PUPA last looked.

    The state that comes back is what was told last time, so a notice is
    given **once**: a deadline two days away is news on Monday and
    nagging on Tuesday.

    The first look is a special case.  Everything in the account is new
    at that moment, and a student told about two hundred assignments
    they already knew about would be told nothing at all.  So the first
    look says only what is urgent, and everything else is simply
    remembered.
    """

    previous = previous or {}
    first_look = not previous
    known = dict(previous.get("assignments") or {})
    known_unread = int(previous.get("unread") or 0)
    known_media = {str(name) for name in (previous.get("media") or [])}

    found: list[dict[str, str]] = []
    current: dict[str, str] = {}
    current_media: list[str] = []

    today = _today()
    soon = today + datetime.timedelta(days=2)

    for work in _every_assignment(records.courses):
        title = str(work.get("title") or "").strip()
        course = str(work.get("course") or "").strip()
        if not title:
            continue
        key = f"{course} {title}".strip()
        current[key] = str(work.get("due") or "")
        if _is_turned_in(work) or _is_given(work):
            continue
        date = as_date(work.get("due", ""))
        if date is None or key in known:
            continue
        if date <= soon:
            if date == today:
                when = "today"
            elif date == today + datetime.timedelta(days=1):
                when = "tomorrow"
            else:
                when = _nice_date(work.get("due", ""))
            found.append(
                {
                    "kind": "deadline",
                    "title": f"{course} — {title}",
                    "text": f"is due {when} and has not been turned in.",
                    "url": _classroom_url(work),
                }
            )
        elif not first_look:
            found.append(
                {
                    "kind": "new",
                    "title": f"{course} — {title}",
                    "text": f"is new, and is due {_nice_date(work.get('due', ''))}.",
                    "url": _classroom_url(work),
                }
            )

    # A file that arrived is a notice too.  The student is told what
    # it is, and not only that a number went up.
    for item in records.media:
        name = str(item.get("name") or "").strip()
        if not name:
            continue
        current_media.append(name)
        if name in known_media:
            continue
        if first_look:
            # Everything in the account is new at the first look, and a
            # student told about every file they already knew about
            # would be told nothing at all.
            continue
        note = str(item.get("note") or "").strip()
        text = " ".join(str(item.get("text") or "").split())
        detail = text[:160] if text else note
        found.append(
            {
                "kind": "file",
                "title": "A new file came to your phone",
                "text": f"{name} -- {detail}" if detail else name,
                "url": "",
            }
        )

    unread = _unread_total(records)
    if unread > known_unread:
        newest = _the_newest_message(records)
        text = "in your WhatsApp groups."
        if newest:
            text = text + " " + newest
        found.append(
            {
                "kind": "messages",
                "title": f"{unread} unread message" + ("" if unread == 1 else "s"),
                "text": text,
                "url": _newest_link_url(records),
            }
        )

    return found, {
        "assignments": current,
        "unread": unread,
        "media": current_media,
    }
