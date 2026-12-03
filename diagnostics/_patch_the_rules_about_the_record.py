"""Write down the lessons about the student's own work.

The student showed Classroom saying "Turned in late" and the assistant
said the work "was not turned in".  Three faults were behind it: the
reader knew none of the words the Classwork list writes, an empty state
was read as "not turned in", and the passage left a gap the model filled
with what it thought was true.

This writes the rules down next to the other 154 and moves the test
count to 1355.

The file is CRLF, and every string here is built with "\\r\\n" so that
the patch matches the bytes that are really in the file.

Usage:
    python diagnostics/_patch_the_rules_about_the_record.py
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


COUNT_OLD = "python run_tests.py            # 1333 tests"
COUNT_NEW = "python run_tests.py            # 1355 tests"

RULE_OLD = lines(
    "154. **A note the answer carries is not shown again in the box under it.**",
    "    The answerer refuses to *add* a note the answer already says, and",
    "    the page keeps the same rule: the note is not said a second time in",
    '    the "Your connections" box. The reply carried "The exam page of',
    "    your SIMS could not be read (nothing was found there).\" twice -- once",
    "    as the answer's last paragraph and once in the box -- and a student",
    "    reads the second copy as a fault in the answer. A box with nothing",
    "    left in it is not drawn at all. The rule is the same one in the two",
    "    places that show the note, so that the two cannot disagree.",
)

RULE_NEW = lines(
    "154. **A note the answer carries is not shown again in the box under it.**",
    "    The answerer refuses to *add* a note the answer already says, and",
    "    the page keeps the same rule: the note is not said a second time in",
    '    the "Your connections" box. The reply carried "The exam page of',
    "    your SIMS could not be read (nothing was found there).\" twice -- once",
    "    as the answer's last paragraph and once in the box -- and a student",
    "    reads the second copy as a fault in the answer. A box with nothing",
    "    left in it is not drawn at all. The rule is the same one in the two",
    "    places that show the note, so that the two cannot disagree.",
    "155. **The chip beside the work is where Classroom says the state.** The",
    "    Classwork list writes it there: \"Completed Assignment\" for work the",
    "    student has handed in, \"Assignment\" for work they have not. The",
    "    chip is read first, and the longer phrase is found first -- \"not",
    "    turned in\" holds \"turned in\" inside it, and \"turned in late\"",
    "    holds it too, so a work that was never handed in was being read as a",
    "    work that was. A single word has to be a whole word: \"template\"",
    "    holds \"late\" inside it, and a piece of work is not late because its",
    "    title mentions a template.",
    "156. **A state that is not there is unknown, and stays unknown.** A",
    "    record that says nothing about what the student did is not a record",
    "    that says they did nothing. The commands said \"not turned in\"",
    "    because there was no state to read, and the student was told they",
    "    had not handed in work they had. An unknown state is said as one:",
    "    \"the classroom does not say whether this has been turned in\".",
    "157. **\"Completed\" and \"late\" are work the student has done.** The",
    "    Classwork list writes \"Completed Assignment\", and Google writes the",
    "    state LATE for work that was handed in late. Both are the student's",
    "    own work, and both are handed in.",
    "158. **The passage must leave no gap.** The passage the model reads",
    "    said only the title and the due date of the work the student had",
    "    handed in, and the model wrote \"was not turned in\" into the gap. A",
    "    passage says the state, and when the classroom says nothing about",
    "    it, the passage says that too -- so there is nothing left to fill.",
    "159. **A warning about another section does not land on the student's",
    "    own section.** The answer quoted a message from the student's own",
    "    class group -- \"CSE401-19\" -- and warned that the time and the room",
    "    in it were not theirs. The section in the row was theirs, and the",
    "    warning was about nothing: there is no time and no room in a",
    "    message. A row that names their own run of the course is theirs, and",
    "    a warning about a time and a room needs a time and a room.",
)


def splice(text: str, old: str, new: str, label: str) -> str:
    """Replace one block, or refuse the whole file."""

    if old not in text:
        raise SystemExit(f"the {label} is not in the file -- nothing was written")
    return text.replace(old, new, 1)


def main() -> int:
    source = AGENTS.read_text(encoding="utf-8", newline="")

    if "155. **The chip beside the work" in source:
        print("the rules are already written down")
        return 0

    patched = splice(source, COUNT_OLD, COUNT_NEW, "the test count")
    patched = splice(patched, RULE_OLD, RULE_NEW, "the last rule")

    AGENTS.write_text(patched, encoding="utf-8", newline="")
    print("patched", AGENTS)
    return 0


if __name__ == "__main__":
    sys.exit(main())
