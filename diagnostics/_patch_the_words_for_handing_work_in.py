"""The words a student uses for handing work in.

"CSE403.17 i have turned in" read **no topic at all**: "turned in" was
not one of the words that mean coursework, so the classroom was never
read and the answer came from the schedules -- the exam rows, not the
assignment the student was asking about.

The words are added to the coursework topic:

* "turned in", "turned it in", "handed in", "submitted", "submit".

They are phrases, and a phrase is matched as it is written, so
"CSE403.17 i have turned in" finds "turned in" and the classroom is
read.

This patch is atomic per file: if any ``old`` string is missing, the
file is not written.

Usage:
    python diagnostics/_patch_the_words_for_handing_work_in.py
"""

from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
PERSONAL = ROOT / "campus_pu" / "personal.py"

NL = "\r\n"


def lines(*parts: str) -> str:
    """The parts as one CRLF block."""

    return NL.join(parts)


OLD = lines(
    '    "coursework": (',
    '        "assignment", "assignments", "homework", "classroom", "deadline",',
    '        "submission", "quiz", "coursework", "due this week",',
)

NEW = lines(
    '    "coursework": (',
    '        "assignment", "assignments", "homework", "classroom", "deadline",',
    '        "submission", "quiz", "coursework", "due this week",',
    "        # The words a student uses for handing the work in.  \"CSE403.17",
    "        # i have turned in\" read no topic at all, so the classroom was",
    "        # never read and the answer came from the schedules -- the exam",
    "        # rows, not the assignment the student was asking about.",
    '        "turned in", "turned it in", "handed in", "submitted", "submit",',
)


def splice(text: str, old: str, new: str, label: str) -> str:
    """Replace one block, or refuse the whole file."""

    if old not in text:
        raise SystemExit(f"the {label} is not in the file -- nothing was written")
    return text.replace(old, new, 1)


def main() -> int:
    source = PERSONAL.read_text(encoding="utf-8", newline="")

    if '"turned in", "turned it in"' in source:
        print("the words are already there")
        return 0

    patched = splice(source, OLD, NEW, "the coursework topic")

    PERSONAL.write_text(patched, encoding="utf-8", newline="")
    print("patched", PERSONAL)
    return 0


if __name__ == "__main__":
    sys.exit(main())
