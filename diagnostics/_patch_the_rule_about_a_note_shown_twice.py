"""Write down the lesson about a note shown twice.

The reply carried the record's own note twice: once as the last
paragraph of the answer, and once more inside the "Your connections" box
under it.  The answerer already refused to *add* a note the answer
carries; the page had no rule and repeated it.

This writes the rule down next to the other 153 and moves the test count
to 1333.

The file is CRLF, and every string here is built with "\\r\\n" so that
the patch matches the bytes that are really in the file.

Usage:
    python diagnostics/_patch_the_rule_about_a_note_shown_twice.py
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


COUNT_OLD = "python run_tests.py            # 1327 tests"
COUNT_NEW = "python run_tests.py            # 1333 tests"

RULE_OLD = lines(
    "153. **A note about a page that would not open is not a claim.** It is",
    "    the record's own words, and the interface shows it to the student",
    "    with the connections it belongs to. Counting it as a sentence that",
    "    carried no citation put an orange warning under a correct answer,",
    "    which reads as though the answer were wrong.",
)

RULE_NEW = lines(
    "153. **A note about a page that would not open is not a claim.** It is",
    "    the record's own words, and the interface shows it to the student",
    "    with the connections it belongs to. Counting it as a sentence that",
    "    carried no citation put an orange warning under a correct answer,",
    "    which reads as though the answer were wrong.",
    "154. **A note the answer carries is not shown again in the box under it.**",
    "    The answerer refuses to *add* a note the answer already says, and",
    "    the page keeps the same rule: the note is not said a second time in",
    "    the \"Your connections\" box. The reply carried \"The exam page of",
    "    your SIMS could not be read (nothing was found there).\" twice -- once",
    "    as the answer's last paragraph and once in the box -- and a student",
    "    reads the second copy as a fault in the answer. A box with nothing",
    "    left in it is not drawn at all. The rule is the same one in the two",
    "    places that show the note, so that the two cannot disagree.",
)


def splice(text: str, old: str, new: str, label: str) -> str:
    """Replace one block, or refuse the whole file."""

    if old not in text:
        raise SystemExit(f"the {label} is not in the file -- nothing was written")
    return text.replace(old, new, 1)


def main() -> int:
    source = AGENTS.read_text(encoding="utf-8", newline="")

    if "154. **A note the answer carries is not shown again" in source:
        print("the rule is already written down")
        return 0

    patched = splice(source, COUNT_OLD, COUNT_NEW, "the test count")
    patched = splice(patched, RULE_OLD, RULE_NEW, "the last rule")

    AGENTS.write_text(patched, encoding="utf-8", newline="")
    print("patched", AGENTS)
    return 0


if __name__ == "__main__":
    sys.exit(main())
