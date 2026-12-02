"""A row must say which day it is, not only what time.

The final-exam schedule writes a **date** and a **time** in every row:
"Date: 4 January 27 Friday; ... Time: 8:00 AM - 10:00 AM".  The join
kept the time and dropped the date, so the line it produced for the
student's own row was

    CSE437, section 19, 8:00 AM - 10:00 AM, Room 217, teacher shasanul

which says what time the exam is on, and never says what day.  The
question "which exam is next" is about the day, and the day was not in
the answer.

A date and a time are two different facts, and a question about *when*
wants both.

Run this once; it is atomic per file.
"""

from __future__ import annotations

import pathlib
import sys

TARGET = pathlib.Path(
    r"C:\Users\Rasel-HR\.minimax-agent\projects\campus-pu"
    r"\campus_pu\crosscheck.py"
)

OLD = '''    def _when(self) -> str:
        """When the row happens."""

        time = self.fields.get("time")
        if time:
            return time
        day = self.fields.get("day") or ""
        start = self.fields.get("start") or ""
        end = self.fields.get("end") or ""
        if day and start:
            if end:
                return f"{day} {start}-{end}"
            return f"{day} {start}"
        date = self.fields.get("date") or ""
        return date
'''

NEW = '''    def _when(self) -> str:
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
'''


def main() -> int:
    raw = TARGET.read_bytes().decode("utf-8")
    if "The date comes first and the clock comes after it" in raw:
        print("already done")
        return 0
    crlf = "\r\n" in raw
    text = raw.replace("\r\n", "\n")
    if text.count(OLD) != 1:
        raise SystemExit("the file does not contain what was expected")
    text = text.replace(OLD, NEW, 1)
    if crlf:
        text = text.replace("\n", "\r\n")
    TARGET.write_bytes(text.encode("utf-8"))
    print("a row says which day it is now")
    return 0


if __name__ == "__main__":
    sys.exit(main())
