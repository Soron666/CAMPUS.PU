"""Write down the lessons about the label and about "turned in".

Two more lessons from the same round:

* "CSE403.17 i have turned in" read **no topic at all**, so the
  classroom was never read and the answer came from the schedules --
  the exam rows, not the assignment the student was asking about.  The
  words a student uses for handing work in are now words that mean
  coursework.
* A **label** is not a passage: "Final Exam Suggestion" names the thing
  and holds none of it, and the list it names is in the chunks that
  follow.  The content comes in beside the label, the way the rows of a
  schedule come in beside its heading.

This patch is atomic per file: if any ``old`` string is missing, the
file is not written.

Usage:
    python diagnostics/_patch_the_rules_about_the_label.py
"""

from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
AGENTS = ROOT / "AGENTS.md"

NL = "\r\n"


def lines(*parts: str) -> str:
    """The parts as one CRLF block."""

    return NL.join(parts)


RULE_OLD = lines(
    "159. **A warning about another section does not land on the student's",
    "    own section.** The answer quoted a message from the student's own",
    "    class group -- \"CSE401-19\" -- and warned that the time and the room",
    "    in it were not theirs. The section in the row was theirs, and the",
    "    warning was about nothing: there is no time and no room in a",
    "    message. A row that names their own run of the course is theirs, and",
    "    a warning about a time and a room needs a time and a room.",
)

RULE_NEW = lines(
    "159. **A warning about another section does not land on the student's",
    "    own section.** The answer quoted a message from the student's own",
    "    class group -- \"CSE401-19\" -- and warned that the time and the room",
    "    in it were not theirs. The section in the row was theirs, and the",
    "    warning was about nothing: there is no time and no room in a",
    "    message. A row that names their own run of the course is theirs, and",
    "    a warning about a time and a room needs a time and a room.",
    "160. **The words a student uses for handing work in are words that mean",
    "    coursework.** \"CSE403.17 i have turned in\" read no topic at all, so",
    "    the classroom was never read and the answer came from the schedules",
    "    -- the exam rows, not the assignment the student was asking about.",
    "    \"Turned in\", \"turned it in\", \"handed in\", \"submitted\" and",
    "    \"submit\" are the words now.",
    "161. **A label is not a passage.** The first chunk of a document is",
    "    sometimes the label of what follows -- \"Final Exam Suggestion\" and",
    "    the group it came from. The label holds the words of the question,",
    "    so it is found, and the list it names is in the chunks that follow.",
    "    The content comes in beside the label, the way the rows of a",
    "    schedule come in beside its heading, and each chunk is quoted with",
    "    its own label so that the citation points at the text the student",
    "    is shown. The chunker is not touched by this: a chunk stays filed",
    "    under the section its own text came from.",
)


def splice(text: str, old: str, new: str, label: str) -> str:
    """Replace one block, or refuse the whole file."""

    if old not in text:
        raise SystemExit(f"the {label} is not in the file -- nothing was written")
    return text.replace(old, new, 1)


def main() -> int:
    source = AGENTS.read_text(encoding="utf-8", newline="")

    if "160. **The words a student uses" in source:
        print("the rules are already written down")
        return 0

    patched = splice(source, RULE_OLD, RULE_NEW, "the last rule")

    AGENTS.write_text(patched, encoding="utf-8", newline="")
    print("patched", AGENTS)
    return 0


if __name__ == "__main__":
    sys.exit(main())
