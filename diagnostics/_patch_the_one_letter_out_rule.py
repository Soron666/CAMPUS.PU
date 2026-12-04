"""One letter typed wrong is one course; one digit typed wrong is another.

"my marks 403" is "my CSE403 marks" with the letters left off, and the
record was asked about the right course -- and then answered with
CSE401.

The rule that matches a code typed almost right -- "my CSC 403 result"
for "my CSE403 result" -- counted **any** one character that differs.
A digit counts too, so CSE403 matched CSE401 and CSE402, and the
student was told their record holds no result for **CSE401**.

The letters of a course code are what a keyboard gets wrong.  A number
is not: CSE401 and CSE403 are two courses and stay two courses.

The file is CRLF, and it stays CRLF.
"""

from __future__ import annotations

import sys
from pathlib import Path

PERSONAL = Path(__file__).resolve().parent.parent / "campus_pu" / "personal.py"


def splice(text: str, old: str, new: str, what: str, eol: str) -> str:
    """Replace one block of the file, once, and say if it was already there."""

    old = old.replace("\n", eol)
    new = new.replace("\n", eol)
    if new in text:
        print(f"  {what}: already done")
        return text
    if old not in text:
        raise SystemExit(f"  {what}: the block to replace was not found")
    print(f"  {what}: patched")
    return text.replace(old, new, 1)


def main() -> int:
    data = PERSONAL.read_bytes()
    text = data.decode("utf-8")
    eol = "\r\n" if "\r\n" in text else "\n"
    print(f"  personal.py is written with {'CRLF' if eol == chr(13) + chr(10) else 'LF'}")

    text = splice(
        text,
        """    The closeness is deliberately tight: **one** character, and only
    among the codes the record actually holds.  CSE403 and CSE404 are
    two courses and stay two courses.
    \"\"\"

    if len(wanted) != len(available) or wanted == available:
        return False
    return sum(1 for a, b in zip(wanted, available) if a != b) == 1""",
        """    The closeness is deliberately tight: **one letter**, and only among
    the codes the record actually holds.  CSE403 and CSE404 are two
    courses and stay two courses -- and so are CSE403 and CSE401, which
    differ by a **digit** and are just as much two courses.  The letters
    of a course code are what a keyboard gets wrong; a number is not.
    \"\"\"

    if len(wanted) != len(available) or wanted == available:
        return False
    differing = [a for a, b in zip(wanted, available) if a != b]
    if len(differing) != 1:
        return False
    return differing[0].isalpha()""",
        "the one letter out rule",
        eol,
    )

    PERSONAL.write_bytes(text.encode("utf-8"))
    print(f"personal.py written: {PERSONAL}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
