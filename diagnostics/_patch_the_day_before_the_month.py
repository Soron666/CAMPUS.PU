"""The day before the month, and the month before the day.

The reader took the month-first spelling first, so "12 Dec 2026" was
read as the twelfth of the month called "Dec" and the year 26 -- the
twentieth of December.  The day-first spelling is the one with a real
month name next to the number, and it is tried first.

Usage:
    python diagnostics/_patch_the_day_before_the_month.py
"""

from __future__ import annotations

import pathlib
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = pathlib.Path(__file__).resolve().parents[1]


def splice(path: pathlib.Path, old: str, new: str, marker: str) -> None:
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
    path.write_bytes(raw.replace(old_bytes, new_bytes, 1))
    print(f"  patched: {path.name} ({marker})")


def main() -> int:
    commands = ROOT / "campus_pu" / "commands.py"

    splice(
        commands,
        '''    match = _MONTH_FIRST.search(text)
    if match:
        name, day, year = match.group(1), match.group(2), match.group(3)
    else:
        match = _DAY_FIRST.search(text)
        if not match:
            return None
        day, name, year = match.group(1), match.group(2), match.group(3)

    month = _MONTHS.get(str(name).strip().lower())
    if not month:
        return None''',
        '''    # The day before the month ("12 Dec 2026") is tried first, because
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
        return None''',
        "the day comes first",
    )

    print("done")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
