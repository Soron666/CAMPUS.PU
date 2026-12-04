"""A date is a date, whichever way the classroom writes it.

The student was told "Nothing is missing: every assignment in your
classrooms has been turned in or graded" and says they still have an
assignment to hand in.  They do: three of them, and the two copies of
the teacher's sheet among them.

The reason is a date that was never read.  The classroom's **page**
writes a due date the way the page writes it -- "Dec 12, 6:00 AM", the
day and the month and no year -- and the reader understood only the
spelling the **API** writes ("2026-12-18").  So every due date the page
gave was dropped on the floor: the work was not overdue, not waiting
and not quiet, and the answer was that nothing was missing.

So the reader reads both spellings, and a date without a year is the
one nearest to today -- a due date in the semester that is running, or
a due date that has passed.

And the reader lives in **one** place: the triage in important.py had a
copy of it, and the copy was wrong in the same way.

Usage:
    python diagnostics/_patch_the_date_the_classroom_writes.py
"""

from __future__ import annotations

import pathlib
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = pathlib.Path(__file__).resolve().parents[1]


def splice(path: pathlib.Path, old: str, new: str, marker: str, count: int = 1) -> None:
    """Put ``new`` in place of ``old``, keeping the file's own line endings."""

    raw = path.read_bytes()
    eol = b"\r\n" if b"\r\n" in raw else b"\n"
    old_bytes = old.replace("\n", eol.decode()).encode("utf-8")
    new_bytes = new.replace("\n", eol.decode()).encode("utf-8")
    if old_bytes not in raw:
        if new_bytes in raw:
            print(f"  already done: {path.name} ({marker})")
            return
        raise SystemExit(f"the text to replace is not in {path.name} ({marker})")
    if raw.count(old_bytes) > 1:
        raise SystemExit(f"the text to replace is not unique in {path.name} ({marker})")
    path.write_bytes(raw.replace(old_bytes, new_bytes, 1))
    print(f"  patched: {path.name} ({marker})")


def rename(path: pathlib.Path, old: str, new: str, marker: str) -> None:
    """Rename every occurrence of a name, keeping the file's own endings."""

    raw = path.read_bytes()
    eol = b"\r\n" if b"\r\n" in raw else b"\n"
    old_bytes = old.encode("utf-8")
    new_bytes = new.encode("utf-8")
    if old_bytes not in raw:
        print(f"  already done: {path.name} ({marker})")
        return
    path.write_bytes(raw.replace(old_bytes, new_bytes))
    print(f"  patched: {path.name} ({marker})")


READER = '''#: The date the classroom's **API** writes: "2026-12-18" (and
#: "2026-12-18T09:00:00Z" after it).
_ISO_DATE = re.compile(r"(\\d{4})-(\\d{1,2})-(\\d{1,2})")

#: The date the classroom's **page** writes: "Dec 12, 6:00 AM".  The day
#: and the month, and no year -- the page shows the day of the month it
#: is in, and the year is the year the course is running in.
_MONTH_FIRST = re.compile(r"([A-Za-z]{3,9})\\s+(\\d{1,2})(?:\\s*,?\\s*(\\d{4}))?")
_DAY_FIRST = re.compile(r"(\\d{1,2})\\s+([A-Za-z]{3,9})(?:\\s*,?\\s*(\\d{4}))?")

#: The months, as the classroom writes them.
_MONTHS = {
    "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3,
    "apr": 4, "april": 4, "may": 5, "jun": 6, "june": 6, "jul": 7, "july": 7,
    "aug": 8, "august": 8, "sep": 9, "sept": 9, "september": 9, "oct": 10,
    "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12,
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

    match = _ISO_DATE.search(text)
    if match:
        try:
            return datetime.date(
                int(match.group(1)), int(match.group(2)), int(match.group(3))
            )
        except ValueError:
            return None

    match = _MONTH_FIRST.search(text)
    if match:
        name, day, year = match.group(1), match.group(2), match.group(3)
    else:
        match = _DAY_FIRST.search(text)
        if not match:
            return None
        day, name, year = match.group(1), match.group(2), match.group(3)

    month = _MONTHS.get(str(name).strip().lower())
    if not month:
        return None
    try:
        day_number = int(day)
    except ValueError:
        return None
    if year:
        try:
            return datetime.date(int(year), month, day_number)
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
'''


def main() -> int:
    commands = ROOT / "campus_pu" / "commands.py"
    important = ROOT / "campus_pu" / "important.py"

    # -- commands.py: the reader -----------------------------------------
    splice(
        commands,
        '''def _as_date(value: str) -> datetime.date | None:
    """A date as Google writes it: "2026-12-18" or "2026-12-18T09:00:00Z"."""

    text = str(value or "").strip()
    if not text:
        return None
    match = re.match(r"(\\d{4})-(\\d{2})-(\\d{2})", text)
    if not match:
        return None
    try:
        return datetime.date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
    except ValueError:
        return None
''',
        READER,
        "the date reader reads both spellings",
    )

    rename(commands, "_as_date(", "as_date(", "the calls use the new name")

    # -- important.py: one reader, not two --------------------------------
    splice(
        important,
        '''def _as_date(value: str) -> datetime.date | None:
    """A date as Google writes it: "2026-12-18" or "2026-12-18T09:00:00Z"."""

    match = re.match(r"(\\d{4})-(\\d{2})-(\\d{2})", str(value or "").strip())
    if not match:
        return None
    try:
        return datetime.date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
    except ValueError:
        return None
''',
        "",
        "the copy of the reader is gone",
    )

    splice(
        important,
        "from .commands import is_assignment, state_is_unknown",
        "from .commands import as_date, is_assignment, state_is_unknown",
        "the triage reads the one reader",
    )

    rename(important, "date = _as_date(due)", "date = as_date(due)", "the triage reads the one reader")

    print("done")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
