"""Arithmetic on the student's own record, done in Python.

A student asks "how many credits will I have if I take three more courses
at three credits each", "how much do I owe", "which of my courses carries
the most credits", "how many days until my final exam".  These are
calculations over facts the record already holds: the register's credit
column, the fee statement's dues, the exam routine's dates.

The calculation is made **here**, in code, and the result is handed to the
model as evidence.  The model is not asked to add up three numbers it was
shown: a model given "1.00, 3.00, 3.00, 3.00" and "add these" will
sometimes add them and sometimes not, and when it does it may produce a
number that is off by a hundred.  A question whose whole content is
arithmetic deserves an answer that is arithmetically right.

The result is a :class:`Calculation` with the arithmetic spelled out, and
it becomes part of the evidence the answer is built from -- the same way a
retrieved passage does.  The answer cites it, so a student can see the
numbers the answer came from and check them.

Two rules keep this honest:

* **The numbers come from the record or from a document, never from the
  model.**  Every figure in a calculation is read out of a row the
  student has, and the rows it was read from are named.
* **No calculation, no answer.**  When the numbers are not there the
  calculation does not happen and the assistant says so, rather than
  estimating.
"""

from __future__ import annotations

import datetime as _dt
import re
from dataclasses import dataclass, field
from typing import Any, Iterable

from .textproc import content_tokens, stem

#: The words that ask for a sum.  "sum up", "total", "add up", "how many
#: in total", "combined".
_SUM_WORDS = ("sum", "total", "add", "added", "adding", "combined", "altogether")

#: The words that ask for the largest or the smallest of something.
_MAX_WORDS = ("most", "highest", "largest", "biggest", "maximum", "max", "heaviest")
_MIN_WORDS = ("least", "lowest", "smallest", "minimum", "min", "fewest", "lightest")

#: The words that ask for an average.
_AVERAGE_WORDS = ("average", "mean", "avg")

#: The words that ask for a count of things.
_COUNT_WORDS = ("how many", "count", "number of")

#: The words that ask for a figure the record states rather than one it
#: has to be worked out from.  "How much do I owe?" is not arithmetic --
#: the amount is printed on the statement -- but the answer still has to
#: come from the record, and it must not be guessed.
_QUOTED_AMOUNT_WORDS = (
    "owe", "owing", "unpaid", "outstanding", "arrears", "balance",
    "how much do i", "how much am i",
)

#: The words that ask for a difference between two things.
_DIFFERENCE_WORDS = ("difference", "gap between", "how many more", "how many less")

#: The words that mean a period of time and a date to count to.
#:
#: "last" is deliberately not in this list.  "Who won the last CSE
#: programming contest?" is not a question about a date, and the word
#: "last" made the assistant count the days to the next exam and offer
#: the student that number as its answer -- a calculation of the right
#: shape for the wrong question.
_UNTIL_WORDS = ("until", "till", "days until", "days before", "how many days")

#: A number written with a decimal point -- "3.5", "0.5".
_NUMBER = re.compile(r"-?\d+(?:\.\d+)?")

#: A time of day, "14:15", "2:45 pm".
_TIME = re.compile(r"\b(\d{1,2}):(\d{2})\b")

#: A date in any of the shapes the university and the documents use:
#: "27 Nov 26", "27-11-2026", "2026-11-27", "27 November 2026".
_MONTHS = {
    "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3,
    "apr": 4, "april": 4, "may": 5, "jun": 6, "june": 6, "jul": 7,
    "july": 7, "aug": 8, "august": 8, "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10, "nov": 11, "november": 11, "dec": 12,
    "december": 12,
}
_DATE_SLASH = re.compile(r"\b(\d{1,2})[/-](\d{1,2})[/-](\d{2,4})\b")
_DATE_ISO = re.compile(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b")
_DATE_TEXT = re.compile(
    r"\b(\d{1,2})\s+([A-Za-z]{3,9})\.?,?\s+(\d{2,4})\b"
)
_DATE_DMY = re.compile(r"\b(\d{1,2})\s+([A-Za-z]{3,9})\b")


@dataclass
class Calculation:
    """The result of one calculation, and where the numbers came from."""

    #: What was asked, in the student's own words.
    question: str = ""

    #: What was computed, in one line -- "5 courses, 13.00 credits".
    summary: str = ""

    #: The numbers that went in and the number that came out, so that the
    #: arithmetic can be checked by reading.
    working: str = ""

    #: The passages the numbers were read out of.  A calculation with no
    #: source is not a calculation.
    sources: list[str] = field(default_factory=list)

    #: The label the answer cites it under.
    label: str = "C1"

    @property
    def text(self) -> str:
        """The passage the model is shown."""

        parts = [f"Calculation -- {self.summary}"]
        if self.working:
            parts.append(self.working)
        if self.sources:
            parts.append("Read from: " + "; ".join(self.sources))
        return "\n".join(parts)


#: The rows that hold a course and its credits, as they come out of the
#: register: "No.: 1; Code: CSE401; Course Title: Software Engineering;
#: Section: 19; Credit: 3.00; Faculty: sumaiyakarim; Semester: Fall-26".
_CREDIT_ROW = re.compile(
    r"Code:\s*(?P<code>[A-Za-z]{2,5}\d{2,4}).*?Credit:\s*(?P<credit>\d+(?:\.\d+)?)",
    re.IGNORECASE | re.DOTALL,
)

#: The same, but for a row that reads "Course Code: CSE401, Credit: 3".
_CREDIT_ROW_LOOSE = re.compile(
    r"(?:Course\s*)?(?:Code|Course)\s*[:=]\s*(?P<code>[A-Za-z]{2,5}\d{2,4})"
    r".{0,200}?(?:Credit|Cr)\s*[:=]\s*(?P<credit>\d+(?:\.\d+)?)",
    re.IGNORECASE | re.DOTALL,
)

#: A row of a schedule that says how many students are in it: "Total
#: Students: 31".
_STUDENTS_ROW = re.compile(
    r"Total\s+Students\s*[:=]\s*(?P<students>[\d,]+)", re.IGNORECASE
)

#: A row of a schedule that says who teaches it: "Course Teacher: nayeemrahman"
#: or "Teacher: nayeemrahman".
_TEACHER_ROW = re.compile(
    r"(?:Course\s*Teacher|Teacher|Faculty)\s*[:=]\s*(?P<teacher>[^;]+)",
    re.IGNORECASE,
)


def _parse_date(text: str) -> _dt.date | None:
    """Read a date out of a row.

    The university and the documents write dates in several shapes, and a
    student asks about "27 Nov" without a year.  A two-digit year is
    read as this century or the last: "26" is 2026.
    """

    if not text:
        return None
    match = _DATE_ISO.search(text)
    if match:
        try:
            return _dt.date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
        except ValueError:
            return None
    match = _DATE_SLASH.search(text)
    if match:
        day, month, year = (int(match.group(i)) for i in (1, 2, 3))
        if year < 100:
            year += 2000
        try:
            return _dt.date(year, month, day)
        except ValueError:
            return None
    match = _DATE_TEXT.search(text)
    if match:
        month = _MONTHS.get(match.group(2).lower())
        year = int(match.group(3))
        if year < 100:
            year += 2000
        if month:
            try:
                return _dt.date(year, month, int(match.group(1)))
            except ValueError:
                return None
    match = _DATE_DMY.search(text)
    if match:
        month = _MONTHS.get(match.group(2).lower())
        if month:
            try:
                return _dt.date(_dt.date.today().year, month, int(match.group(1)))
            except ValueError:
                return None
    return None


def _numbers(text: str) -> list[float]:
    """Every number in a piece of text.

    The university writes money with a thousands separator -- "35,100,
    Taka" -- and that comma must not read as two numbers.  So the
    separator is taken out before the numbers are read.
    """

    found: list[float] = []
    cleaned = re.sub(r"(?<=\d),(?=\d\d\d(?!\d))", "", text or "")
    for match in _NUMBER.finditer(cleaned):
        try:
            found.append(float(match.group(0)))
        except ValueError:
            continue
    return found


def _sum_up(numbers: Iterable[float]) -> float:
    """Add numbers up exactly.

    :func:`round` is used to two places because a credit total of
    13.000000000000002 is not a credit total, and because the money the
    student owes has two places on it.
    """

    return round(sum(numbers), 2)


def wants_calculation(question: str) -> bool:
    """Is this question asking for arithmetic?

    The test is not "does it contain a number" -- "what is my CGPA 3.63"
    is not a calculation -- but "does it ask for something that has to be
    worked out".  A sum, an average, a maximum, a difference, a count, a
    number of days.
    """

    lowered = (question or "").lower()
    tokens = set(content_tokens(lowered))
    if not tokens:
        return False

    for word in _SUM_WORDS + _MAX_WORDS + _MIN_WORDS + _AVERAGE_WORDS + _DIFFERENCE_WORDS:
        if word in lowered:
            return True
    for word in _COUNT_WORDS:
        if word in lowered:
            return True
    if any(word in lowered for word in _QUOTED_AMOUNT_WORDS):
        return True
    # A question about the classes on a day: "what classes do I have
    # today?", "how many classes do I have on Monday?".  The answer is a
    # count of the timetable's rows that fall on that day, and the count
    # is made in code.
    if _names_a_day(lowered) and any(
        word in lowered for word in ("class", "classes", "lecture", "lectures")
    ):
        return True
    if "next class" in lowered or "next classes" in lowered:
        return True
    if tokens & {stem(word) for word in _UNTIL_WORDS}:
        # "How many days until my final exam?" is a calculation over the
        # exam date.  It only becomes one if there is a date to count
        # to, and that is decided later.
        return True
    # "3 + 2", "12*4", "100 - 30" -- arithmetic written out.
    if re.search(r"\d\s*[+\-*/x×]\s*\d", lowered):
        return True
    return False


def _register_credits(rows: Iterable[str]) -> list[tuple[str, float, str]]:
    """The credit column of the register: "(CSE401, 3.00, the row)"."""

    found: list[tuple[str, float, str]] = []
    for row in rows:
        match = _CREDIT_ROW.search(row) or _CREDIT_ROW_LOOSE.search(row)
        if not match:
            continue
        code = match.group("code").upper()
        try:
            credit = float(match.group("credit"))
        except ValueError:
            continue
        found.append((code, credit, row))
    return found


def register_credits(rows: Iterable[str]) -> dict[str, float]:
    """The credit hours of each course, keyed by the course code.

    A CGPA is a credit-weighted number, so the credit hours of the
    courses are needed before one can be worked out.  They are on the
    student's own register, in a column that is already there -- this
    reads that column and nothing else.

    A course that is not in the register is simply not in the answer:
    its credits are unknown, and no number is invented for them.
    """

    found: dict[str, float] = {}
    for code, credit, _row in _register_credits(rows):
        found.setdefault(code, credit)
    return found


def _course_credit_total(rows: Iterable[str]) -> tuple[float, list[str], str]:
    """The total credit of the register, and the rows it came from."""

    entries = _register_credits(rows)
    if not entries:
        return 0.0, [], ""
    total = _sum_up(credit for _, credit, _ in entries)
    working = " + ".join(f"{credit:.2f}" for _, credit, _ in entries)
    return total, [row for _, _, row in entries], working


def calculate(
    question: str,
    *,
    register_rows: Iterable[str] = (),
    fee_rows: Iterable[str] = (),
    profile_values: Iterable[str] = (),
    exam_rows: Iterable[str] = (),
    document_rows: Iterable[str] = (),
    schedule_rows: Iterable[str] = (),
    today: _dt.date | None = None,
) -> Calculation | None:
    """Work out what the question asks for, if it asks for arithmetic.

    Returns ``None`` when the question asks for no arithmetic, or when the
    numbers it needs are not in the record -- an honest "there is nothing
    to add up" is better than a guess.
    """

    if not wants_calculation(question):
        return None

    lowered = (question or "").lower()
    today = today or _dt.date.today()

    # -- the classes on a day -------------------------------------------
    #
    # "What classes do I have today?" and "How many classes do I have on
    # Monday?" are questions about the timetable, and the answer is
    # counted here rather than asked of the model.  The record prints
    # the day a class meets; counting the rows that fall on the day the
    # student asked about is arithmetic, and a model asked to count
    # five rows may count them wrongly.
    #
    # And the answer is often **none**, which is an answer: a student
    # with no class on Monday was told their record held nothing, when
    # what their record says is that Monday is empty.
    if schedule_rows:
        on_a_day = _classes_on_a_day(question, list(schedule_rows), today)
        if on_a_day is not None:
            return on_a_day
        next_class = _next_class(question, list(schedule_rows), today)
        if next_class is not None:
            return next_class

    # The register's credit column, read once.  Every calculation below
    # works from these rows and from nothing else.
    total, source_rows, working = _course_credit_total(register_rows)
    entries = _register_credits(register_rows)

    # -- the arithmetic over a document the student uploaded -----------
    #
    # "Sum up the total students across the rows of the schedule I
    # uploaded" is a sum over the rows of a file, and the rows carry a
    # "Total Students" column.  The sum is made here over those rows.
    #
    # It is read **before** the register, because the question says
    # which rows it means: "the schedule I uploaded" is not the
    # student's own register, and answering with the register's credit
    # column would be answering a different question.
    if document_rows and _mentions_a_document(lowered):
        over_document = _document_calculation(
            question, list(document_rows), lowered
        )
        if over_document is not None:
            return over_document

    # -- the arithmetic the student asked for -------------------------
    #
    # The order matters.  "If I take three more courses at three credits
    # each, how many credits will I have?" is a question about a
    # *hypothetical* total, and the plain total of what is registered now
    # is the wrong answer to it.  So the added-courses case is read
    # before the plain one, and the plain one is only read when the
    # question did not ask about a change.
    added = _added_credits(lowered)
    if added is not None and source_rows:
        extra, per_course, count = added
        result = _sum_up([total, extra])
        return Calculation(
            question=question,
            summary=(
                f"{total:.2f} credits now, plus {extra:.2f} = {result:.2f} credits"
            ),
            working=(
                f"{total:.2f} + ({count} x {per_course:.2f} = {extra:.2f}) = {result:.2f}"
            ),
            sources=source_rows[:6],
        )

    # -- a total over the register's credit column --------------------
    #
    # "How many credits have I earned?" is a question about the credits
    # behind the degree -- the lifetime figure the profile prints
    # ("Credits Completed: 110") -- and not about the credits of the
    # courses being taken this semester (13.00).  Adding up the
    # register's column would answer a different question with a
    # number that looks right, so the earned figure is read off the
    # profile when the profile holds one.
    if source_rows and _asks_for_total(question):
        if _asks_about_credits_earned(lowered):
            earned = _credits_earned(profile_values)
            if earned is not None:
                amount, row = earned
                return Calculation(
                    question=question,
                    summary=f"the credits earned behind the degree are {amount:.0f}",
                    working=f"credits completed on the profile = {amount:.0f}",
                    sources=[row] if row else [],
                )
        return Calculation(
            question=question,
            summary=(
                f"{len(source_rows)} registered courses, {total:.2f} credits in total"
            ),
            working=f"{working} = {total:.2f}",
            sources=source_rows[:6],
        )

    # -- the largest or the smallest credit in the register -------------
    if source_rows:
        wants_max = any(word in lowered for word in _MAX_WORDS)
        wants_min = any(word in lowered for word in _MIN_WORDS)
        if wants_max or wants_min:
            picked = (
                max(entries, key=lambda item: item[1])
                if wants_max
                else min(entries, key=lambda item: item[1])
            )
            word = "most" if wants_max else "least"
            return Calculation(
                question=question,
                summary=(
                    f"{picked[0]} carries the {word} credit: {picked[1]:.2f} credits"
                ),
                working=(
                    "credits of every registered course: "
                    + ", ".join(f"{code} {credit:.2f}" for code, credit, _ in entries)
                ),
                sources=[picked[2]],
            )

    # -- the average credit in the register ----------------------------
    if source_rows and any(word in lowered for word in _AVERAGE_WORDS):
        average = round(total / len(entries), 2)
        return Calculation(
            question=question,
            summary=(
                f"the average credit of {len(entries)} registered courses is "
                f"{average:.2f}"
            ),
            working=(
                f"({working}) / {len(entries)} = {average:.2f}"
            ),
            sources=source_rows[:6],
        )

    # -- the arithmetic over a document the student uploaded -----------
    #
    # "Sum up the total students across the rows of the schedule I
    # uploaded" is a sum over the rows of a file, and the rows carry a
    # "Total Students" column.  The sum is made here over those rows.
    if document_rows:
        over_document = _document_calculation(
            question, list(document_rows), lowered
        )
        if over_document is not None:
            return over_document

    # -- how many days until a date -----------------------------------
    if any(stem(word) in set(content_tokens(lowered)) for word in _UNTIL_WORDS):
        days, date_text, row = _days_until(exam_rows, today)
        if days is not None:
            return Calculation(
                question=question,
                summary=(
                    f"{days} day{'s' if days != 1 else ''} from today "
                    f"({today.isoformat()}) to {date_text}"
                ),
                working=f"{date_text} - {today.isoformat()} = {days} days",
                sources=[row] if row else [],
            )

    # -- the money owed ------------------------------------------------
    if any(
        word in lowered
        for word in ("owe", "due", "dues", "unpaid", "pay", "outstanding", "arrears")
    ):
        dues = _dues(fee_rows)
        if dues is not None:
            amount, row = dues
            return Calculation(
                question=question,
                summary=f"the amount shown as due is {amount:.2f}",
                working=f"total due on the statement = {amount:.2f}",
                sources=[row] if row else [],
            )

    return None


#: The credits behind the degree, as the profile prints them.  SIMS
#: prints the profile as "241000001: 3.63 (Rumana Haque,
#: Registered, Spring-24, Fall-26, Bachelor of Science in Computer
#: Science and Engineering, 13 credits, 110 credits)" -- the last two
#: numbers are the credits taken and the credits completed.
_CREDITS_EARNED = re.compile(
    r"([\d,]+(?:\.\d+)?)\s*credits?,\s*([\d,]+(?:\.\d+)?)\s*credits?\s*\)",
    re.IGNORECASE,
)


def _credits_earned(profile_values: Iterable[str]) -> tuple[float, str] | None:
    """The credits behind the degree, as the profile prints them.

    The two credit figures are the last two numbers in the profile's
    own line: the credits taken this semester and the credits
    completed over the degree.  They are read from *that* line and not
    from the whole passage, because the passage also carries the
    account balance -- a number that is not a credit at all.
    """

    for value in profile_values:
        match = _CREDITS_EARNED.search(value or "")
        if match:
            try:
                completed = float(match.group(2).replace(",", ""))
            except ValueError:
                continue
            return completed, value
    return None


#: The words that mean the question is about a *document* -- a file the
#: student uploaded or a page the university published -- rather than
#: about the student's own record.  The rows of a document and the rows
#: of the register are different rows and the question says which.
_DOCUMENT_WORDS = (
    "uploaded", "upload", "document", "file", "schedule i uploaded",
    "i uploaded", "pdf", "notice", "routine i", "the schedule",
    "attached", "attachment",
)


def _mentions_a_document(lowered: str) -> bool:
    """Is the question about the rows of a document?"""

    return any(word in lowered for word in _DOCUMENT_WORDS)


#: The days of the week, as the record prints them.
_WEEKDAYS = (
    "monday", "tuesday", "wednesday", "thursday", "friday", "saturday",
    "sunday",
)


def _names_a_day(lowered: str) -> bool:
    """Does the question name a day?"""

    words = set(re.findall(r"[a-z]+", lowered))
    if words & set(_WEEKDAYS):
        return True
    return bool(words & {"today", "tomorrow"})


def _classes_on_a_day(
    question: str, rows: list[str], today: _dt.date
) -> Calculation | None:
    """The classes the student has on the day the question names.

    The question names a day -- "today", "tomorrow", "Monday" -- and the
    record prints the day each class meets.  The rows that fall on that
    day are the answer, and the count of them is the answer to "how
    many".

    "Today" is resolved against the real date, because the record does
    not say which day it is.
    """

    lowered = (question or "").lower()
    day: str | None = None
    label = ""

    words = set(re.findall(r"[a-z]+", lowered))
    for name in _WEEKDAYS:
        if name in words:
            day = name
            label = name.title()
            break
    if day is None:
        if "today" in words:
            day = today.strftime("%A").lower()
            label = "today (" + today.strftime("%A %d %B %Y") + ")"
        elif "tomorrow" in words:
            day = (today + _dt.timedelta(days=1)).strftime("%A").lower()
            label = "tomorrow (" + (today + _dt.timedelta(days=1)).strftime("%A") + ")"
        else:
            return None

    if not any(word in lowered for word in ("class", "classes", "lecture", "lectures")):
        return None

    matched = [row for row in rows if f"day: {day}" in row.lower()]
    if not matched:
        return Calculation(
            question=question,
            summary=f"you have no classes on {label}",
            working=(
                "the classes in the timetable meet on "
                + ", ".join(sorted({_day_of(row) for row in rows if _day_of(row)}))
                + f"; none of them is {label}"
            ),
            sources=rows[:4],
        )
    return Calculation(
        question=question,
        summary=(
            f"you have {len(matched)} class{'es' if len(matched) != 1 else ''} on {label}: "
            + ", ".join(_course_of(row) for row in matched)
        ),
        working="; ".join(_row_summary(row) for row in matched),
        sources=matched[:6],
    )


def _next_class(
    question: str, rows: list[str], today: _dt.date
) -> Calculation | None:
    """The next class the student has, after today.

    The timetable repeats every week, so "next" means the soonest class
    still to come: one later today, or the first one on the next day of
    the week that has a class.  The record prints the day and the time,
    so the answer is made here rather than asked of the model.
    """

    lowered = (question or "").lower()
    if "next class" not in lowered and "next classes" not in lowered:
        return None

    now = _dt.datetime.combine(today, _dt.time.min)
    weekday = today.weekday()

    timed: list[tuple[int, float, str, str]] = []
    for row in rows:
        day = _day_of(row)
        if day not in _WEEKDAYS:
            continue
        index = _WEEKDAYS.index(day)
        start = _start_of(row)
        timed.append((index, start, day, row))
    if not timed:
        return None

    candidates: list[tuple[int, float, str, str]] = []
    for index, start, day, row in timed:
        # How many days from today.
        ahead = (index - weekday) % 7
        when = ahead * 24 * 60 + start
        if ahead == 0 and start <= 0:
            # Today's class has already started; it is not the next one.
            continue
        candidates.append((when, start, day, row))
    if not candidates:
        return None

    candidates.sort(key=lambda item: (item[0], item[1]))
    when, start, day, row = candidates[0]
    days = int(when // (24 * 60))
    stamp = (today + _dt.timedelta(days=days)).strftime("%A %d %B %Y")
    when_text = _time_text(start)

    return Calculation(
        question=question,
        summary=(
            f"your next class is {_course_of(row)} on {stamp} at {when_text}"
        ),
        working=(
            "today is "
            + today.strftime("%A %d %B %Y")
            + "; the classes in the timetable: "
            + "; ".join(
                f"{_course_of(r)} {_day_of(r)} {_time_text(_start_of(r))}"
                for _, _, _, r in sorted(timed, key=lambda item: (item[0], item[1]))
            )
        ),
        sources=[row],
    )


def _start_of(row: str) -> float:
    """The start time of a schedule row, in minutes after midnight."""

    match = re.search(r"start:\s*(\d{1,2}):(\d{2})", row or "", re.IGNORECASE)
    if not match:
        return 0.0
    return int(match.group(1)) * 60 + int(match.group(2))


def _time_text(minutes: float) -> str:
    """Minutes after midnight as a clock time."""

    hour = int(minutes // 60)
    minute = int(minutes % 60)
    return f"{hour:02d}:{minute:02d}"


def _day_of(row: str) -> str:
    """The day a schedule row meets on."""

    match = re.search(r"day:\s*([A-Za-z]+)", row or "", re.IGNORECASE)
    return match.group(1).lower() if match else ""


def _course_of(row: str) -> str:
    """The course a schedule row is about."""

    match = re.search(r"course:\s*([A-Za-z0-9]+)", row or "", re.IGNORECASE)
    return match.group(1).upper() if match else "a class"


def _row_summary(row: str) -> str:
    """A schedule row as one readable line."""

    parts = []
    for key, name in (
        ("course", "course"), ("section", "section"), ("day", "day"),
        ("start", "start"), ("end", "end"), ("room", "room"),
        ("faculty", "teacher"),
    ):
        match = re.search(rf"{key}:\s*([^;]+)", row or "", re.IGNORECASE)
        if match:
            parts.append(f"{name} {match.group(1).strip()}")
    return ", ".join(parts)


def _document_calculation(
    question: str, rows: list[str], lowered: str
) -> Calculation | None:
    """Arithmetic over the rows of a document the student uploaded.

    Two questions are answered here: the sum of a column ("sum up the
    total students across the rows") and the row that is the largest or
    the smallest of one ("which teacher takes the most courses").
    """

    # -- a sum over a column -------------------------------------------
    wants_sum = any(word in lowered for word in _SUM_WORDS)
    if wants_sum:
        students: list[tuple[float, str]] = []
        for row in rows:
            match = _STUDENTS_ROW.search(row)
            if not match:
                continue
            try:
                students.append((float(match.group("students").replace(",", "")), row))
            except ValueError:
                continue
        if students:
            total = _sum_up(value for value, _ in students)
            working = " + ".join(f"{value:.0f}" for value, _ in students)
            return Calculation(
                question=question,
                summary=(
                    f"{len(students)} rows, {total:.0f} students in total"
                ),
                working=f"{working} = {total:.0f}",
                sources=[row for _, row in students[:6]],
            )

    # -- the row that is the most or the least of something ------------
    wants_max = any(word in lowered for word in _MAX_WORDS)
    wants_min = any(word in lowered for word in _MIN_WORDS)
    if wants_max or wants_min:
        teachers: dict[str, int] = {}
        rows_by_teacher: dict[str, str] = {}
        for row in rows:
            match = _TEACHER_ROW.search(row)
            if not match:
                continue
            teacher = match.group("teacher").strip().strip(";,")
            if not teacher:
                continue
            teachers[teacher] = teachers.get(teacher, 0) + 1
            rows_by_teacher.setdefault(teacher, row)
        if teachers:
            picked = (
                max(teachers.items(), key=lambda item: (item[1], item[0]))
                if wants_max
                else min(teachers.items(), key=lambda item: (item[1], item[0]))
            )
            teacher, count = picked
            word = "most" if wants_max else "least"
            return Calculation(
                question=question,
                summary=(
                    f"{teacher} takes the {word} courses: {count} "
                    f"row{'s' if count != 1 else ''}"
                ),
                working="rows per teacher: " + ", ".join(
                    f"{name} {number}" for name, number in sorted(teachers.items())
                ),
                sources=[rows_by_teacher[teacher]],
            )
    return None


#: The words that mean the credits *behind the degree*, as opposed to
#: the credits of the courses being taken right now.  They are two
#: different numbers -- 110 and 13 -- and answering one question with
#: the other is a wrong answer that looks right.
_EARNED_WORDS = ("earned", "completed", "accumulated", "total earned")

#: The words that mean the credits of *this* semester's courses.
_TAKEN_WORDS = ("taken", "this semester", "current semester", "registered", "taking")


def _asks_about_credits_earned(lowered: str) -> bool:
    """Is the question about the credits behind the degree?

    "How many credits have I earned?" is about the degree.  "How many
    credits have I taken this semester?" is about the courses on the
    register.  The word "earned" is the one that decides it, and when
    neither word is there the semester's courses are meant.
    """

    if any(word in lowered for word in _TAKEN_WORDS):
        return False
    return any(word in lowered for word in _EARNED_WORDS)


def _asks_for_total(question: str) -> bool:
    """Is the question asking for a total of the register's credits?"""

    lowered = (question or "").lower()
    if any(word in lowered for word in _MAX_WORDS + _MIN_WORDS + _AVERAGE_WORDS):
        return False
    if "credit" not in lowered and "credits" not in lowered:
        return False
    return (
        any(word in lowered for word in _SUM_WORDS)
        or "how many" in lowered
        or "total" in lowered
    )


def _added_credits(lowered: str) -> tuple[float, float, int] | None:
    """Read "3 more courses at 3 credits each" out of a question.

    Returns the total to add, the credit of one course and how many.
    """

    match = re.search(
        r"(\d+(?:\.\d+)?)\s*(?:more\s+)?(?:courses?|subjects?|classes?)?\s*"
        r"(?:of|at|with|worth|worth of)\s*(\d+(?:\.\d+)?)\s*(?:credits?|credit hours?)",
        lowered,
    )
    if match:
        count = float(match.group(1))
        each = float(match.group(2))
        return round(count * each, 2), each, int(count)
    match = re.search(
        r"(\d+(?:\.\d+)?)\s*(?:more\s+)?(?:courses?|subjects?|classes?)\s*"
        r"(?:at|of|with|worth)\s*(\d+(?:\.\d+)?)",
        lowered,
    )
    if match:
        count = float(match.group(1))
        each = float(match.group(2))
        return round(count * each, 2), each, int(count)
    match = re.search(
        r"(\d+(?:\.\d+)?)\s*(?:credits?|credit hours?)\s*(?:each|per course|a piece)?",
        lowered,
    )
    if match and "more" in lowered:
        each = float(match.group(1))
        count_match = re.search(r"(\d+)\s*more", lowered)
        count = int(count_match.group(1)) if count_match else 1
        return round(count * each, 2), each, count
    return None


def _days_until(
    exam_rows: Iterable[str], today: _dt.date
) -> tuple[int | None, str, str]:
    """How many days from today to the soonest date in the rows."""

    best: tuple[_dt.date, str, str] | None = None
    for row in exam_rows:
        date = _parse_date(row)
        if date is None:
            continue
        if date < today:
            continue
        if best is None or date < best[0]:
            best = (date, row, "")
    if best is None:
        return None, "", ""
    date, row, _ = best
    return (date - today).days, date.isoformat(), row


def _dues(fee_rows: Iterable[str]) -> tuple[float, str] | None:
    """The amount the fee statement shows as due.

    The statement prints several totals and they are not the same
    number: "Total Tuition and Other Fees" is what the semester costs,
    "Total Semester Waiver" is what was waived off it, and "Total Dues"
    is what is still owed.  A student asking "how much do I owe" wants
    the last one, and answering with the first is wrong in the way that
    costs a student money.

    The order of the search is the order of preference: the total that
    is explicitly called the dues, then the amount still to be paid, and
    only then the dues line by itself.
    """

    wanted = (
        ("total dues",),
        ("total fees to be paid",),
        ("to be paid in current semester",),
        ("semester dues",),
    )
    for phrases in wanted:
        for row in fee_rows:
            lowered = row.lower()
            if any(phrase in lowered for phrase in phrases):
                numbers = _numbers(row)
                if numbers:
                    return numbers[-1], row
    return None
