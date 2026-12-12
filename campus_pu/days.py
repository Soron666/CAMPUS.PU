"""What day is a question about.

A student asks "what do I need to study tomorrow?" and the document
they taught PUPA says "Day 1: Sun 13 Dec".  The word the student used
is in no document, and the date the document uses is in no question --
so the search looked for a word the answer does not contain, and
every official page that happens to say "study" outranked the plan.

So a relative date word is resolved to the explicit date it means, and
that date is what is searched for and what the gate judges.  The same
for a weekday name, and for a misspelling of either: "tommory" is
"tomorrow" one letter away, which is close enough to be the same word
and is **not** a student's name.

Nothing here is about a study timetable.  Any document laid out by
date -- a plan, a routine, a diary, a list of things to do on a day --
is answered the same way.
"""

from __future__ import annotations

import datetime
import difflib
import re
from typing import Any

#: The relative date phrases, and how far from today each one is.  A
#: phrase is checked before the single words, because "a day after
#: tomorrow" contains the word "tomorrow" and is not tomorrow.
_RELATIVE_PHRASES: dict[str, int] = {
    "day after tomorrow": 2,
    "day before yesterday": -2,
}

#: The relative date words, and how far from today each one is.
_RELATIVE: dict[str, int] = {
    "today": 0,
    "tonight": 0,
    "tomorrow": 1,
    "yesterday": -1,
}

#: The weekday names, Monday first.
_WEEKDAYS: tuple[str, ...] = (
    "monday",
    "tuesday",
    "wednesday",
    "thursday",
    "friday",
    "saturday",
    "sunday",
)

#: How close a misspelling may be to a date word and still be that word.
#: "tommory" is "tomorrow" with letters dropped and one wrong -- four
#: edits by a strict count, which is why the bar is a similarity ratio
#: and not a distance: 0.67 for "tommory", 0.80 for "tommorw", and 0.57
#: for "tonmoy", which is a name and must stay one.  Date words are a
#: closed set of eleven words, so the closest has to be clearly ahead
#: of the next as well.
_SIMILARITY = 0.62
_CLEAR_MARGIN = 0.08


def _words(text: str) -> list[str]:
    return re.findall(r"[A-Za-z]+", (text or "").lower())


def _closest(word: str, options: tuple[str, ...]) -> str:
    """The date word this word was most likely meant to be.

    A misspelling is a misspelling, not a different word: "tommory" is
    "tomorrow" mis-typed, and "tommorw" is "tomorrow" with the last two
    letters swapped.  The bar is a similarity ratio -- 0.62, above the
    0.57 a name like "tonmoy" scores against "tomorrow" -- and the
    closest option has to be clearly ahead of the next, because a date
    word resolved wrongly answers a different day, which is worse than
    no answer.
    """

    if len(word) < 5 or not word.isalpha():
        return ""
    scored = sorted(
        (
            (difflib.SequenceMatcher(None, word, option).ratio(), option)
            for option in options
            if abs(len(option) - len(word)) <= 2
        ),
        reverse=True,
    )
    if not scored or scored[0][0] < _SIMILARITY:
        return ""
    if len(scored) > 1 and scored[0][0] - scored[1][0] < _CLEAR_MARGIN:
        return ""
    return scored[0][1]


class _Day:
    """The day a word of the question resolves to."""

    def __init__(self, word: str, when: datetime.date | None) -> None:
        self.word = word
        self.when = when

    def __bool__(self) -> bool:
        return bool(self.word)

    def as_gate(self, gate_query: str, day_words: str) -> str:
        """The question with the day word replaced by the date it means.

        The gate judges the question as asked, so a misspelling cannot
        make it more forgiving -- but a word that **means** a date is
        judged by that date, because the document says the date and
        never the word.  Only the one word is replaced.
        """

        text = str(gate_query or "")
        word = self.word
        if not word:
            return text
        replaced = re.sub(
            r"\b" + re.escape(word) + r"\b",
            day_words,
            text,
            count=1,
            flags=re.IGNORECASE,
        )
        return replaced if replaced != text else text

    def __str__(self) -> str:
        return self.word


def _weekday_date(name: str, today: datetime.date) -> datetime.date:
    """The next date with this weekday name, today included."""

    target = _WEEKDAYS.index(name)
    delta = (target - today.weekday()) % 7
    return today + datetime.timedelta(days=delta)


#: An explicit date: "13 Dec", "13 December", "13 Dec 2026", "Dec 13".
_EXPLICIT_DATE = re.compile(
    r"\b(\d{1,2})(?:st|nd|rd|th)?\s+"
    r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*"
    r"(?:\s*,?\s*(\d{4}|\d{2}))?\b"
    r"|\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\s+"
    r"(\d{1,2})(?:st|nd|rd|th)?\b",
    re.IGNORECASE,
)
_MONTHS = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12,
}


def _explicit_date(text: str, today: datetime.date) -> datetime.date | None:
    """The date an explicit date in the text means, or ``None``.

    A heading is dated explicitly -- "Day 1: Sun 13 Dec" -- and a
    relative word resolves to the same date, so this is the reader
    that lets the two be compared.  A year is taken when it is written;
    without one, the date is read in the year of ``today``, moved a
    year forward when it has already passed and is far behind, because
    a plan for January written in December is for the January coming.
    """

    found = _EXPLICIT_DATE.search(text or "")
    if not found:
        return None
    if found.group(1):
        day = int(found.group(1))
        month = _MONTHS[found.group(2).lower()[:3]]
        year_text = found.group(3)
    else:
        month = _MONTHS[found.group(4).lower()[:3]]
        day = int(found.group(5))
        year_text = None
    if year_text:
        year = int(year_text)
        if year < 100:
            year += 2000
    else:
        year = today.year
    try:
        when = datetime.date(year, month, day)
    except ValueError:
        return None
    if not year_text and when < today - datetime.timedelta(days=180):
        try:
            when = datetime.date(year + 1, month, day)
        except ValueError:
            return when
    return when


#: A numbered day: "Day 2", "day three".
_NUMBERED_DAY = re.compile(r"\bday\s+(\d{1,2}|one|two|three|four|five|six|seven)\b", re.IGNORECASE)
_NUMBER_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7}


def the_numbered_day(text: str) -> int:
    """The numbered day a question is about: "Day 2" -> 2, or 0 for none.

    A plan laid out by numbered days -- "Day 1: Sun 13 Dec", "Day 2: Mon
    14 Dec" -- is asked about by its number as often as by its date, and
    the number is in the question in the same words the document uses.
    """

    found = _NUMBERED_DAY.search(text or "")
    if not found:
        return 0
    token = found.group(1).lower()
    return int(token) if token.isdigit() else _NUMBER_WORDS.get(token, 0)


def the_day_in(text: str, *, today: datetime.date | None = None) -> _Day:
    """The day a question is about: a relative word, a weekday, or a
    misspelling of either.

    "tomorrow" -> the date after today.  "Monday" -> the next Monday.
    "tommory" -> tomorrow, because it is one letter away and nothing
    else in the language is that close.

    A word that is merely similar to a date word is not one: "tonmoy"
    is a name, and it stays a name.
    """

    today = today or datetime.date.today()
    lowered = (text or "").lower()
    for phrase, offset in _RELATIVE_PHRASES.items():
        if phrase in lowered:
            return _Day(phrase, today + datetime.timedelta(days=offset))
    explicit = _explicit_date(text, today)
    if explicit is not None:
        return _Day("", explicit)
    words = _words(text)
    options = tuple(_RELATIVE) + _WEEKDAYS
    for word in words:
        if word in _RELATIVE:
            return _Day(word, today + datetime.timedelta(days=_RELATIVE[word]))
        if word in _WEEKDAYS:
            return _Day(word, _weekday_date(word, today))
        close = _closest(word, options)
        if close in _RELATIVE:
            return _Day(word, today + datetime.timedelta(days=_RELATIVE[close]))
        if close in _WEEKDAYS:
            return _Day(word, _weekday_date(close, today))
    return _Day("", None)


def the_date_named(day: Any) -> datetime.date | None:
    """The date a resolved day means."""

    when = getattr(day, "when", None)
    return when if isinstance(when, datetime.date) else None


def day_words(when: datetime.date) -> str:
    """A date the way a document writes it: "13 Dec Sun"."""

    return "%d %s %s" % (when.day, when.strftime("%b"), when.strftime("%A")[:3])


def names_this_day(block: str, when: datetime.date) -> bool:
    """Does this block name this date -- as its own heading, not in passing?

    A plan mentions other days inside a day's block: "On Fri 18 Dec, do
    30-45 minutes of light skimming" is the last block of the 13-17 Dec
    timetable, and a question about **today** (12 Dec) must not be
    answered with it.  So a block names a day only when the date is in
    its first line -- the heading a day's block is filed under -- or
    when the date is the only date in the block and appears as a
    standalone heading.

    Both parts of a date have to be there: the day number alone matches
    every month, and the month alone matches every year.
    """

    if not when:
        return False
    lowered = (block or "").lower()
    first_line = lowered.splitlines()[0] if lowered.splitlines() else ""
    month = when.strftime("%b").lower()
    full_month = when.strftime("%B").lower()
    day_number = str(when.day)

    def has_date(text: str) -> bool:
        return day_number in text and (month in text or full_month in text)

    if has_date(first_line):
        return True
    # A block whose only heading is a date, with the date as its first
    # tokens and nothing before it.
    stripped = lowered.lstrip()
    return stripped.startswith(day_number) and has_date(stripped[:40])
