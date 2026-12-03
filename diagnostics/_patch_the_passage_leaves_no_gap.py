"""The classroom passage has to leave no gap for the model to fill.

The passage the model reads said only this about the assignment the
student had handed in:

    Assignment: Assignment 1 -- course 263 CSE403.17 Internet and Web
    Technologies, due Oct 23, 3:00 PM

The state was missing, because the reader did not know the word the
Classwork list writes.  A line with a gap in it is an invitation: the
model filled the gap with "was not turned in", and the student was told
they had not handed in work they had.

So the passage now says the state in the words a person would use, and
when the classroom says nothing about it, it says that too:

    Assignment: Assignment 1 -- course 263 CSE403.17 Internet and Web
    Technologies, due Oct 23, 3:00 PM, turned in -- the classroom shows
    it as completed

There is no gap left to fill, and the words are the ones the commands
use, so the two cannot say different things.

This patch is atomic per file: if any ``old`` string is missing, the
file is not written.

Usage:
    python diagnostics/_patch_the_passage_leaves_no_gap.py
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


IMPORT_OLD = "from .commands import is_assignment"
IMPORT_NEW = "from .commands import is_assignment, state_in_words"

STATE_OLD = lines(
    "                # The state is only said when there is one.  \"state \"",
    "                # with nothing after it reads like a mistake, and the",
    "                # answer quotes it.",
    "                state = f\", state {work['state']}\" if work.get(\"state\") else \"\"",
    "                label = _WORK_LABELS.get(",
    "                    str(work.get(\"type\") or \"\").lower(), \"Assignment\"",
    "                )",
    "                if not is_assignment(work):",
    '                    label = "Material (not an assignment, nothing to hand in)"',
    "                lines.append(",
    '                    f"{label}: "',
    "                    f\"{work.get(\'title\', \'\')} -- course \"",
    "                    f\"{course.get(\'name\', \'\')}, due {work.get(\'due\') or \'no due date\'}\"",
    "                    f\"{state}\"",
    "                )",
)

STATE_NEW = lines(
    "                # The state is said in the words a person would use,",
    "                # and when the classroom says nothing about it, that is",
    "                # said as well.  A line with a gap in it is where the",
    "                # model writes what it thinks is true: the state was",
    "                # missing, and the answer said the work had not been",
    "                # turned in.",
    "                label = _WORK_LABELS.get(",
    "                    str(work.get(\"type\") or \"\").lower(), \"Assignment\"",
    "                )",
    "                if not is_assignment(work):",
    '                    label = "Material (not an assignment, nothing to hand in)"',
    "                    state = \"\"",
    "                else:",
    "                    state = f\", {state_in_words(work)}\"",
    "                lines.append(",
    '                    f"{label}: "',
    "                    f\"{work.get(\'title\', \'\')} -- course \"",
    "                    f\"{course.get(\'name\', \'\')}, due {work.get(\'due\') or \'no due date\'}\"",
    "                    f\"{state}\"",
    "                )",
)


def splice(text: str, old: str, new: str, label: str) -> str:
    """Replace one block, or refuse the whole file."""

    if old not in text:
        raise SystemExit(f"the {label} is not in the file -- nothing was written")
    return text.replace(old, new, 1)


def main() -> int:
    source = PERSONAL.read_text(encoding="utf-8", newline="")

    if "state_in_words" in source:
        print("the passage already says the state")
        return 0

    patched = splice(source, IMPORT_OLD, IMPORT_NEW, "the import of the commands")
    patched = splice(patched, STATE_OLD, STATE_NEW, "the state in the passage")

    PERSONAL.write_text(patched, encoding="utf-8", newline="")
    print("patched", PERSONAL)
    return 0


if __name__ == "__main__":
    sys.exit(main())
