"""The student's own rows come first.

The passage said what the student can take, and then -- twenty-four
lines later -- said which rows are the student's own.  Every line of
those twenty-four was somebody else's exam, with their time and their
room, and the rows that answer "which exam is next" were the last
thing in the passage.

So the passage answered a different question first, and the model read
it and said that the documents did not hold the answer.  The rows were
there.  They were simply at the end.

The student's own rows now come first, and the warning about the rows
that are not theirs comes after them -- every row still says whose it
is, so nothing is read as somebody else's.

Run this once; it is atomic per file.
"""

from __future__ import annotations

import pathlib
import sys

TARGET = pathlib.Path(
    r"C:\Users\Rasel-HR\.minimax-agent\projects\campus-pu"
    r"\campus_pu\crosscheck.py"
)

OLD = '''    # The warning comes first.  A student who asks about a course that
    # is not theirs has to be told so before the times and the rooms,
    # or the answer reads as though the row were theirs.
    if not_mine:
'''

NEW = '''    # The student's own rows come first.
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
    for row in mine:
        lines.append(
            f"THIS ROW IS THE STUDENT'S -- {row.code}, section {row.section}: "
            f"{row.summary()}"
        )

    for row in own_rows:
        lines.append(
            f"The student's own class -- {row.summary()}"
        )

    if not_mine:
'''

OLD_TWO = '''    for row in mine:
        lines.append(
            f"THIS ROW IS THE STUDENT'S -- {row.code}, section {row.section}: "
            f"{row.summary()}"
        )

    for row in other_section:
'''

NEW_TWO = '''    for row in other_section:
'''


def main() -> int:
    raw = TARGET.read_bytes().decode("utf-8")
    if "The student's own rows come first." in raw:
        print("already done")
        return 0
    crlf = "\r\n" in raw
    text = raw.replace("\r\n", "\n")
    for old, new in ((OLD, NEW), (OLD_TWO, NEW_TWO)):
        if text.count(old) != 1:
            raise SystemExit("the file does not contain what was expected")
        text = text.replace(old, new, 1)
    if crlf:
        text = text.replace("\n", "\r\n")
    TARGET.write_bytes(text.encode("utf-8"))
    print("the student's own rows come first now")
    return 0


if __name__ == "__main__":
    sys.exit(main())
