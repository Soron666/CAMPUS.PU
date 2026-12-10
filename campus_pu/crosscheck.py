"""The student's register, checked against the schedules they have.

A university publishes one schedule for everybody: an exam routine
lists EEE311 in section 15 and in section 16, and only one of them is
the student's.  SIMS knows which -- the register says which sections the
student is in -- and the routine says when and where.  Neither half is
an answer on its own; together they are the exact answer.

So the two are joined here, in code, before the model is asked.  The
model is given the join, not the two halves and a request to work it
out: a model asked to compare twelve rows of a table with a list of
course codes will confidently pick the wrong row.

Three things come out of the join, and all three matter:

* **the row that is the student's** -- the course is on the register and
  the section matches;
* **the row that is nearly the student's** -- the same course in a
  section that is not theirs, which is a fact about their course and not
  a fact about them;
* **the rows that are nobody's** -- the courses on the schedule that are
  not on the register at all.  This is the one that saves a student from
  the wrong answer: a student who uploads the EEE lab routine while
  their register is all CSE is told that the routine is not theirs,
  rather than being handed a time and a room that belong to somebody
  else.

The join is deterministic and it is made once, in code.  It is also
bounded: a schedule with two hundred rows does not become two hundred
lines of prompt, because the rows that are not on the register are
summarised by their course codes.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Iterable

#: A course code, as it appears in a row: "EEE311", "CSE401".  The
#: letters are matched without regard to case, because a row read out of
#: a document and a code typed by a student have to meet.
_CODE_RE = re.compile(r"\b([A-Za-z]{2,4}\d{3})\b")

#: The row keys that hold the course code.  "Course Teacher" is not one
#: of them, which is why the keys are matched whole and not by prefix.
_CODE_KEYS = frozenset({"course code", "course", "code"})

#: The row keys that hold the section.
_SECTION_KEYS = frozenset({"section", "sec"})

#: The authorities that mean "the student handed us this".
_OWN_AUTHORITIES = frozenset({"supplied", "student correction"})

#: How many rows of a schedule that is not the student's are listed
#: before the list is cut short.  A student needs to see that their
#: courses are not in the routine; they do not need all two hundred
#: rows of it.
_MAX_OTHER_ROWS = 12


@dataclass
class ScheduleRow:
    """One row of a schedule, and what the register says about it."""

    code: str
    section: str
    text: str
    document: str = ""
    origin: str = ""
    #: The section the student is in for this course, if the register
    #: knows the course at all.
    register_section: str = ""
    #: True when the row came from the student's own record rather than
    #: from a document.
    own_record: bool = False
    #: The labelled values of the row -- "Day: Friday", "Room: 219".
    #: They are kept so the row can be put in one line, and a passage
    #: of one-line rows is evidence rather than a list the model can
    #: copy out word for word.
    fields: dict[str, str] = field(default_factory=dict)

    @property
    def mine(self) -> bool:
        """Is this the student's own run of the course?"""

        if not self.register_section or not self.section:
            return False
        return self.section.strip() == self.register_section.strip()

    @property
    def on_register(self) -> bool:
        """Is the course on the student's register at all?"""

        return bool(self.register_section)

    def _when(self) -> str:
        """When the row happens.

        A row in the university's own final-exam schedule carries a
        **date** and a **time**, and they are two different facts: the
        time is "8:00 AM - 10:00 AM" and the date is "4 January 27
        Friday".  The time was returned and the date was dropped, so the
        line said what time the exam was on and never said which day --
        and the question "which exam is next" is about the day.

        So the date comes first and the clock comes after it, and a row
        that has only one of the two still says that one.
        """

        date = self.fields.get("date") or ""
        clock = ""
        time = self.fields.get("time") or ""
        day = self.fields.get("day") or ""
        start = self.fields.get("start") or ""
        end = self.fields.get("end") or ""
        if time:
            clock = time
        elif day and start:
            clock = f"{day} {start}-{end}" if end else f"{day} {start}"
        if date and clock:
            return f"{date}, {clock}"
        return clock or date

    def summary(self) -> str:
        """The row in one line, without the labels.

        The raw row is "SL: 2; Date: 19 January 27 Tuesday; Course Code:
        EEE311; Section: 16; Time: 2:15 PM - 3:45 PM; Total Students:
        27; Room: 404; Course Teacher: rakibuddin".  A model handed
        that will copy it out, and a student reading the copy learns
        nothing.  One line -- "EEE311, section 16, 2:15 PM - 3:45 PM,
        Room 404, teacher rakibuddin" -- is evidence the model has to
        turn into an answer.
        """

        parts = [self.code]
        if self.section:
            parts.append(f"section {self.section}")
        detail = self.detail()
        if detail:
            parts.append(detail)
        return ", ".join(parts)

    def detail(self) -> str:
        """The row without its course code and its section.

        The line that carries a row says which row it is -- the code and
        the section -- so the line does not say them a second time.  It
        is what a line about **another copy of the same row** has to
        hold: "the uploaded routine says 11 Dec. 26 2026, 8:00 AM -
        10:00 AM, Room 614", read against the record's own row.
        """

        parts: list[str] = []
        when = self._when()
        if when:
            parts.append(when)
        room = self.fields.get("room")
        if room:
            parts.append(f"Room {room}")
        teacher = self.fields.get("course teacher") or self.fields.get("faculty")
        if teacher:
            parts.append(f"teacher {teacher}")
        return ", ".join(parts)


def _key_of(piece: str) -> tuple[str, str]:
    """Split a "Key: Value" piece of a row.

    The full stop matters.  The university's own final-exam schedule
    writes the section as "Sec.: 19", and a key that keeps the full
    stop is a key that matches nothing: the row was read with no
    section at all, so the join could not tell the student's own row
    from the same course in somebody else's section, and the student
    was quoted somebody else's date, room and teacher.
    """

    key, _, value = piece.partition(":")
    return key.strip().lower().rstrip("."), value.strip()


def parse_row(
    text: str,
    *,
    document: str = "",
    origin: str = "",
    own_record: bool = False,
) -> ScheduleRow | None:
    """One schedule row, read out of a line of labelled values.

    The two shapes that turn up are the same shape: "Course Code: EEE311;
    Section: 15; Time: 9:30 AM" from a PDF table, and "Course: CSE403;
    Section: 17; Day: Friday; Start: 15:50:00" from SIMS.  A row
    without a course code is not a schedule row.
    """

    line = (text or "").strip()
    if not line:
        return None

    code = ""
    section = ""
    fields: dict[str, str] = {}
    for piece in line.split(";"):
        key, value = _key_of(piece)
        if not value:
            continue
        fields.setdefault(key, value)
        if not code and key in _CODE_KEYS:
            match = _CODE_RE.search(value.upper())
            if match:
                code = match.group(1)
        elif not section and key in _SECTION_KEYS:
            section = value

    if not code:
        return None

    return ScheduleRow(
        code=code,
        section=section,
        text=line,
        document=document,
        origin=origin,
        own_record=own_record,
        fields=fields,
    )


def parse_rows(
    text: str,
    *,
    document: str = "",
    origin: str = "",
    own_record: bool = False,
) -> list[ScheduleRow]:
    """Every schedule row in a block of text.

    Rows are separated by blank lines in a PDF table and by newlines in
    a SIMS table, so both are tried and the rows that come out are the
    ones that carry a course code.
    """

    rows: list[ScheduleRow] = []
    seen: set[tuple[str, str]] = set()

    for block in re.split(r"\n\s*\n|\n", text or ""):
        row = parse_row(
            block,
            document=document,
            origin=origin,
            own_record=own_record,
        )
        if row is None:
            continue
        key = (row.code, row.section)
        if key in seen:
            continue
        seen.add(key)
        rows.append(row)

    return rows


def parse_record_rows(labels: Iterable[str]) -> list[ScheduleRow]:
    """The rows of the student's own record.

    Each label of the record is one row, and a label may be written
    across two lines -- a table cell and the cell under it -- so each
    label is read on its own and is not split by the newline.

    Two labels can be the same course in the same section -- the class
    and the exam of one course are both there -- and the one that names
    a day is the exam, so the exam is the one that is kept.
    """

    rows: list[ScheduleRow] = []
    kept: dict[tuple[str, str], ScheduleRow] = {}
    for label in labels:
        row = parse_row(
            str(label or ""),
            document="your own SIMS record",
            origin="SIMS",
            own_record=True,
        )
        if row is None:
            continue
        key = (row.code, row.section)
        before = kept.get(key)
        if before is None or (
            row.fields.get("date") and not before.fields.get("date")
        ):
            kept[key] = row
    for row in kept.values():
        rows.append(row)
    return rows


def rows_from_chunks(
    chunks: Iterable[Any],
    *,
    own_only: bool = False,
) -> list[ScheduleRow]:
    """The schedule rows the index holds, one row at a time.

    ``own_only`` limits the reading to the documents the student handed
    over.  It is off by default because a published routine is a
    routine for everybody, and the register is what says which row of it
    is the student's.
    """

    rows: list[ScheduleRow] = []
    seen: set[tuple[str, str, str]] = set()
    for chunk in chunks:
        authority = str(getattr(chunk, "authority", "") or "").strip().lower()
        if own_only and authority not in _OWN_AUTHORITIES:
            continue
        title = str(getattr(chunk, "title", "") or "your schedule")
        for row in parse_rows(
            str(getattr(chunk, "text", "") or ""),
            document=title,
        ):
            # A table is split across chunks, so the same row can be
            # read out of two of them -- the chunker has no way of
            # knowing where the row ends.  The row is counted once.
            key = (row.code, row.section, row.text)
            if key in seen:
                continue
            seen.add(key)
            rows.append(row)
    return rows


def mark(
    rows: list[ScheduleRow],
    register: Iterable[Any],
) -> list[ScheduleRow]:
    """Say, for each row, which section the student is in for it.

    The register is a list of courses with a section each.  A row whose
    course is not on the register keeps an empty ``register_section``,
    and that empty value is the whole point: it is how the passage says
    "this row is not yours".
    """

    sections: dict[str, str] = {}
    for course in register:
        code = str(getattr(course, "code", "") or "").upper()
        if code:
            sections[code] = str(getattr(course, "section", "") or "")

    for row in rows:
        row.register_section = sections.get(row.code, "")
    return rows


def register_codes(register: Iterable[Any]) -> list[str]:
    """The course codes on the student's register, in the order given."""

    codes: list[str] = []
    for course in register:
        code = str(getattr(course, "code", "") or "").upper()
        if code and code not in codes:
            codes.append(code)
    return codes


#: The months, so that two spellings of one day are one day.  The
#: document says "4 January 27" and the record says "4 Jan 27", and a
#: comparison that read the words would call them two different days.
_MONTHS = {
    "jan": 1,
    "feb": 2,
    "mar": 3,
    "apr": 4,
    "may": 5,
    "jun": 6,
    "jul": 7,
    "aug": 8,
    "sep": 9,
    "oct": 10,
    "nov": 11,
    "dec": 12,
}

#: The date of a row, as the schedules write it: the day, the month,
#: and the year in two digits -- "18 Dec, 26", "4 Dec. 26 Friday",
#: "27 November 26 Friday", "4 January 27 Monday".
_ROW_DATE = re.compile(r"(\d{1,2})\s+([A-Za-z]{3,9})\.?,?\s+(\d{2,4})")


def _the_day(text: str) -> str:
    """The day a row's date names, as a month and a day.

    Two dates that are the same day are written differently by the two
    sources: the document says "11 Dec. 26 2026" and the record says
    "18 Dec, 26".  So the day and the month are read out of the text,
    the month is turned into its number, and the two are compared as
    those -- "12-11" and "12-18".  Nothing else is read: the year is
    written differently by the two as well, and the day is what an
    exam is moved by.

    An empty string means the text does not name a day that can be
    read, and two rows that do not name one are never called
    different.
    """

    match = re.search(r"(\d{1,2})\s*([A-Za-z]{3,9})", text or "")
    if not match:
        return ""
    month = _MONTHS.get(match.group(2)[:3].lower())
    if not month:
        return ""
    return "%02d-%02d" % (month, int(match.group(1)))


#: The time of a row's day, as the schedules write it: "8:00 AM - 10:00
#: AM", "08:00 am".
_ROW_CLOCK = re.compile(r"(\d{1,2})[:.](\d{2})\s*([ap]m)?", re.IGNORECASE)


def _the_clock(row: ScheduleRow) -> int:
    """The minutes after midnight the row's day starts at.

    A row says when its day starts in one of two ways: the record says
    "Start: 08:00 am", and a schedule says "Time: 8:00 AM - 10:00 AM".
    Both are read, and the day that starts earlier is the earlier day
    when two exams fall on the same date -- which is the ordinary
    case, because a university puts a student's exams on one day.
    """

    for key in ("start", "time"):
        text = str(row.fields.get(key, "") or "")
        if not text:
            continue
        match = _ROW_CLOCK.search(text)
        if not match:
            continue
        hour = int(match.group(1))
        minute = int(match.group(2))
        marker = (match.group(3) or "").lower()
        if marker.startswith("p") and hour < 12:
            hour += 12
        return hour * 60 + minute
    return 0


def _the_date(text: str) -> date | None:
    """The day a row's date names, as a day.

    The schedules write their dates the way the university writes them:
    the day, the month, and the year in two digits -- "18 Dec, 26",
    "4 Dec. 26 Friday", "27 November 26 Friday".  So the three are read
    out of the text and the year is made of the century the university
    is in.

    A date that cannot be read is None, and a row without a date is not
    a row that has been.
    """

    match = _ROW_DATE.search(text or "")
    if not match:
        return None
    month = _MONTHS.get(match.group(2)[:3].lower())
    if not month:
        return None
    year = match.group(3)
    try:
        whole = int(year) if len(year) == 4 else 2000 + int(year)
        return date(whole, month, int(match.group(1)))
    except ValueError:
        return None


def as_passage(
    rows: list[ScheduleRow],
    register: Iterable[Any],
    *,
    own_rows: list[ScheduleRow] | None = None,
    record_rows: list[ScheduleRow] | None = None,
) -> str:
    """The join, written as a passage the model can be shown.

    It says which rows are the student's, which rows are the same course
    in a section that is not theirs, and which courses in the schedules
    are not on the register at all.  A row that is not theirs is still a
    fact about their course, and saying so is the difference between an
    exact answer and a plausible one.
    """

    register = list(register)
    if not register:
        return ""

    own_rows = list(own_rows or [])
    mine = [row for row in rows if row.mine]
    other_section = [row for row in rows if row.on_register and not row.mine]
    not_mine = [row for row in rows if not row.on_register]

    lines: list[str] = []

    codes = register_codes(register)
    if codes:
        lines.append(
            "The student's SIMS register lists: " + ", ".join(codes) + "."
        )

    # The student's own rows come first.
    #
    # They used to come last: the passage said what the student can
    # take, and then -- twenty-four lines later -- said which rows are
    # the student's own.  Every line of those twenty-four was somebody
    # else's exam, with their time and their room, and the rows that
    # answer "which exam is next" were the last thing in the passage.
    #
    # So the passage answered a different question first, and the model
    # read it and said that the documents did not hold the answer.  The
    # rows were there.  They were simply at the end.
    #
    # The warning about the rows that are not theirs still comes before
    # their times and their rooms, so a row that is not the student's
    # is never read as though it were: every row says whose it is.
    # The record is read now and a document is a copy made earlier, so
    # when the two say different things about the same exam the record
    # is the one that is current.  An exam can be moved: the routine the
    # student uploaded said CSE403 was on the 11th, their own record
    # said the 18th, and the answer gave the 11th because the passage
    # held both and said nothing about which was which.
    #
    # So the passage says it, and the row it calls the student's own is
    # the record's row -- the one that was read now.
    current_by_key: dict[tuple[str, str], ScheduleRow] = {}
    for row in record_rows or []:
        key = (row.code, row.section)
        kept = current_by_key.get(key)
        # A row that names a day is an exam and a row that does not is
        # a class, and the exam is the one the record is asked about.
        if kept is None or (
            row.fields.get("date") and not kept.fields.get("date")
        ):
            current_by_key[key] = row

    # Which of the student's own exams is the next one.
    #
    # The model is told the day it is, and a model is good at reading a
    # date -- but when the question is "next exam" it takes the
    # **first** row it is given, and the first row of a schedule is the
    # first row of the document, which is often an exam that has
    # already been.  So the next one is named here, in code, where it
    # is known.
    #
    # The record is the truth about what is still to come: it is read
    # now and it holds the student's exams with their dates.  The
    # documents are the fallback when the record is not there.
    today = date.today()
    dated: list[tuple[date, ScheduleRow]] = []
    source = list(record_rows or []) or [row for row in mine if row.fields.get("date")]
    for row in source:
        when = _the_date(row.fields.get("date", ""))
        if when is not None:
            dated.append((when, row))
    dated.sort(key=lambda pair: (pair[0], _the_clock(pair[1]), pair[1].code))

    still_to_come = [pair for pair in dated if pair[0] >= today]
    if still_to_come:
        first_day = still_to_come[0][0]
        same_day = [pair for pair in still_to_come if pair[0] == first_day]
        lines.append(
            "THE NEXT EXAM -- %s, section %s: %s"
            % (same_day[0][1].code, same_day[0][1].section, same_day[0][1].detail())
        )
        for _when, row in same_day[1:]:
            lines.append(
                "AND ON THE SAME DAY -- %s, section %s: %s"
                % (row.code, row.section, row.detail())
            )

    for row in mine:
        current = current_by_key.get((row.code, row.section))
        document_day = _the_day(row.fields.get("date", ""))
        record_day = _the_day(current.fields.get("date", "")) if current else ""
        if current is not None and document_day and record_day and document_day != record_day:
            lines.append(
                f"THIS ROW IS THE STUDENT'S -- {current.code}, section {current.section}: "
                f"{current.detail()} (from their own record, read now)"
            )
            lines.append(
                f"AN OLDER COPY OF A DOCUMENT SAYS OTHERWISE -- "
                f"{row.code}, section {row.section}: the uploaded routine says "
                f"{row.detail()}.  An exam can be moved, so the record, which "
                f"was read just now, is the one to believe."
            )
            continue
        when = _the_date(row.fields.get("date", ""))
        note = " (this one has already been)" if when is not None and when < today else ""
        lines.append(
            f"THIS ROW IS THE STUDENT'S -- {row.code}, section {row.section}: "
            f"{row.summary()}{note}"
        )

    for row in own_rows:
        lines.append(
            f"The student's own class -- {row.summary()}"
        )

    if not_mine:
        by_document: dict[str, list[ScheduleRow]] = {}
        for row in not_mine:
            by_document.setdefault(row.document or "a schedule", []).append(row)
        for document, group in by_document.items():
            # The time and the room are in the list too: a student who
            # asks "when is my EEE311 lab exam?" has to be told both
            # when it is and that the row is not theirs.
            listed = ", ".join(
                f"{row.code} section {row.section} ({row.summary()})"
                if row.section
                else row.summary()
                for row in group[:_MAX_OTHER_ROWS]
            )
            extra = len(group) - _MAX_OTHER_ROWS
            if extra > 0:
                listed += f", and {extra} more"
            lines.append(
                f"IMPORTANT -- in \"{document}\" these courses are NOT on the "
                f"student's register, so those rows are not the student's "
                f"exam: {listed}."
            )

    for row in other_section:
        lines.append(
            f"NOT the student's section -- {row.code}, section {row.section} "
            f"in a document the student supplied, while the register says "
            f"section {row.register_section}: {row.summary()}"
        )

    if not lines:
        return ""

    # The passage has to **speak the question's words**.
    #
    # The rows are the student's own exams and their own classes, with
    # the dates on them -- and the passage did not say so.  So a model
    # asked "which exam is next" looked for the word "exam", did not
    # find it here, and found it in a WhatsApp message instead: it
    # answered with a classmate saying "tomorrow there is an exam at
    # eight" and the date was nowhere.
    #
    # The rule the rescue already states is the rule that answers it: a
    # passage that speaks to the question's words is the answer.
    return (
        "The student's register, checked against the schedules they have. "
        "These are the student's own rows in those schedules -- their exams "
        "and their classes -- with the dates on them:\n"
        + "\n".join(lines)
    )
