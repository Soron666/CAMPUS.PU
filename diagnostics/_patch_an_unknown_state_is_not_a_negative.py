"""A state that is not there is not "not turned in".

The record held no state for the work the student had handed in, and
every place that asked "has this been handed in?" read the empty answer
as "no".  So the student was told they had not handed in work they had
handed in, and their own page said "Turned in late".

Three things change here:

* **"completed" and "late" are handed in.**  The Classwork list writes
  "Completed Assignment" for work that was handed in, and Google writes
  the state ``LATE`` for work that was handed in late.  Both are work
  the student has done.
* **An unknown state stays unknown.**  A record that says nothing about
  what the student did is not evidence that they did nothing, and the
  commands say so rather than guessing.
* **The words are in one place.**  ``state_in_words`` is what the
  commands and the passage both use, so they cannot say two different
  things about the same piece of work.

This patch is atomic per file: if any ``old`` string is missing, the
file is not written.

Usage:
    python diagnostics/_patch_an_unknown_state_is_not_a_negative.py
"""

from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
COMMANDS = ROOT / "campus_pu" / "commands.py"

NL = "\r\n"


def lines(*parts: str) -> str:
    """The parts as one CRLF block."""

    return NL.join(parts)


STATES_OLD = lines(
    "#: The states Google Classroom uses for a student's own submission.",
    '_TURNED_IN = ("turned in", "returned")',
    '_GIVEN = ("graded",)',
    "",
    "#: The state Google Classroom writes when a piece of work has not been",
    '#: handed in.  It is checked first, because "not turned in" contains',
    '#: "turned in", and a work that was never handed in is not a work that',
    "#: was handed in.",
    '_NOT_TURNED_IN = ("not turned in", "created")',
)

STATES_NEW = lines(
    "#: The states Google Classroom uses for a student's own submission.",
    "#:",
    '#: "completed" is here because the Classwork list writes "Completed',
    '#: Assignment" for work the student has handed in, and "late" is here',
    "#: because Google writes the state ``LATE`` for work that was handed",
    "#: in late.  Both are work the student has done.",
    '_TURNED_IN = ("turned in", "returned", "completed")',
    '_GIVEN = ("graded",)',
    "",
    "#: The state Google Classroom writes when a piece of work has not been",
    '#: handed in.  It is checked first, because "not turned in" contains',
    '#: "turned in", and a work that was never handed in is not a work that',
    "#: was handed in.",
    '_NOT_TURNED_IN = ("not turned in", "created")',
)

TURNED_IN_OLD = lines(
    "    state = submission_state(work)",
    "    if any(mark in state for mark in _NOT_TURNED_IN):",
    "        return False",
    "    return any(mark in state for mark in _TURNED_IN)",
)

TURNED_IN_NEW = lines(
    "    state = submission_state(work)",
    "    if any(mark in state for mark in _NOT_TURNED_IN):",
    "        return False",
    "    if any(mark in state for mark in _TURNED_IN):",
    "        return True",
    "    # Google's own word for work that was handed in late is LATE, and",
    "    # it is a whole word: a state is never a sentence.",
    "    return \"late\" in state.split()",
)

GIVEN_OLD = lines(
    "def is_given(work: dict[str, Any]) -> bool:",
    '    """Has this been marked by the teacher?"""',
    "",
    "    state = submission_state(work)",
    "    return any(mark in state for mark in _GIVEN)",
)

GIVEN_NEW = lines(
    "def is_given(work: dict[str, Any]) -> bool:",
    '    """Has this been marked by the teacher?"""',
    "",
    "    state = submission_state(work)",
    "    return any(mark in state for mark in _GIVEN)",
    "",
    "",
    "def state_is_unknown(work: dict[str, Any]) -> bool:",
    '    """Does the record say nothing about what the student did?',
    "",
    "    A record that says nothing is not a record that says the student",
    "    did nothing.  The Classwork list leaves the state off a piece of",
    "    work when it has nothing to say about it, and the old Classroom",
    "    wrote states this reader has never heard of.  When the state is",
    "    unknown, the student is told that it is unknown.",
    '    """',
    "",
    "    return not str(",
    '        work.get("submission_state") or work.get("state") or ""',
    "    ).strip()",
    "",
    "",
    "def state_in_words(work: dict[str, Any]) -> str:",
    '    """What the student did with a piece of work, in plain words.',
    "",
    "    One place decides how a state is said, so that the commands and",
    "    the passage the model reads cannot say two different things",
    "    about the same piece of work.",
    '    """',
    "",
    "    state = submission_state(work)",
    "    if not state:",
    '        return "the classroom does not say whether this has been turned in"',
    "    if \"not turned in\" in state or state == \"created\":",
    '        return "not turned in"',
    "    if \"missing\" in state:",
    '        return "not turned in -- the classroom shows it as missing"',
    "    if state == \"late\":",
    '        return "turned in late"',
    "    if \"turned in late\" in state:",
    '        return "turned in late"',
    "    if \"graded\" in state:",
    '        return "graded"',
    "    if \"returned\" in state:",
    '        return "returned"',
    "    if \"completed\" in state:",
    '        return "turned in -- the classroom shows it as completed"',
    "    if \"turned in\" in state:",
    '        return "turned in"',
    "    if \"draft\" in state:",
    '        return "still a draft"',
    '    return f"the classroom says: {state}"',
)

ASSIGNMENTS_OLD = lines(
    "    for work in works:",
    '        state = "turned in" if _is_turned_in(work) else (',
    '            "graded" if _is_given(work) else "not turned in"',
    "        )",
)

ASSIGNMENTS_NEW = lines(
    "    for work in works:",
    "        state = state_in_words(work)",
)

MISSING_OLD = lines(
    "    overdue = [",
    "        work",
    "        for work in works",
    "        if not _is_turned_in(work)",
    "        and not _is_given(work)",
    "        and (date := _as_date(work.get(\"due\", \"\"))) is not None",
    "        and date < today",
    "    ]",
)

MISSING_NEW = lines(
    "    # A piece of work whose state the classroom does not say is not",
    "    # called missed: the record is quiet, and a quiet record is not a",
    "    # saying that the student did nothing.  It is listed apart, with",
    "    # the truth about it.",
    "    overdue = [",
    "        work",
    "        for work in works",
    "        if not _is_turned_in(work)",
    "        and not _is_given(work)",
    "        and not state_is_unknown(work)",
    "        and (date := _as_date(work.get(\"due\", \"\"))) is not None",
    "        and date < today",
    "    ]",
    "    quiet = [",
    "        work",
    "        for work in works",
    "        if not _is_turned_in(work)",
    "        and not _is_given(work)",
    "        and state_is_unknown(work)",
    "        and (date := _as_date(work.get(\"due\", \"\"))) is not None",
    "        and date < today",
    "    ]",
)

MISSING_LINES_OLD = lines(
    "    lines = []",
    "    if overdue:",
    '        lines.append("**Past its due date and not turned in:**")',
    '        lines.append("")',
    "        for work in overdue:",
    "            lines.append(",
    '                f"- {work.get(\'title\', \'\')} -- {work.get(\'course\', \'\')}, "',
    '                f"was due {_nice_date(work.get(\'due\', \'\'))}"',
    "            )",
    '        lines.append("")',
)

MISSING_LINES_NEW = lines(
    "    lines = []",
    "    if overdue:",
    '        lines.append("**Past its due date and not turned in:**")',
    '        lines.append("")',
    "        for work in overdue:",
    "            lines.append(",
    '                f"- {work.get(\'title\', \'\')} -- {work.get(\'course\', \'\')}, "',
    '                f"was due {_nice_date(work.get(\'due\', \'\'))}"',
    "            )",
    '        lines.append("")',
    "    if quiet:",
    "        lines.append(",
    '            "**Past its due date, and the classroom does not say whether "',
    '            "it was handed in:**"',
    "        )",
    '        lines.append("")',
    "        for work in quiet:",
    "            lines.append(",
    '                f"- {work.get(\'title\', \'\')} -- {work.get(\'course\', \'\')}, "',
    '                f"was due {_nice_date(work.get(\'due\', \'\'))} -- and the "',
    '                "classroom does not say whether it was handed in"',
    "            )",
    '        lines.append("")',
)

SUBMITTED_OLD = lines(
    "        phrases=(",
    '            "what have i submitted",',
    '            "what have i turned in",',
    '            "submitted",',
    '            "turned in",',
    "        ),",
    '        description="What you have already handed in.",',
)

SUBMITTED_NEW = lines(
    "        phrases=(",
    '            "what have i submitted",',
    '            "what have i turned in",',
    '            "my completed assignments",',
    '            "completed assignments",',
    '            "what have i completed",',
    '            "assignments i completed",',
    '            "assignments i have completed",',
    '            "finished assignments",',
    '            "submitted",',
    '            "turned in",',
    "        ),",
    '        description="What you have already handed in.",',
)


def splice(text: str, old: str, new: str, label: str) -> str:
    """Replace one block, or refuse the whole whole file."""

    if old not in text:
        raise SystemExit(f"the {label} is not in the file -- nothing was written")
    return text.replace(old, new, 1)


def main() -> int:
    source = COMMANDS.read_text(encoding="utf-8", newline="")

    if "def state_is_unknown" in source:
        print("the commands already know an unknown state")
        return 0

    patched = splice(source, STATES_OLD, STATES_NEW, "the list of states")
    patched = splice(patched, TURNED_IN_OLD, TURNED_IN_NEW, "the turned-in test")
    patched = splice(patched, GIVEN_OLD, GIVEN_NEW, "the given test")
    patched = splice(patched, ASSIGNMENTS_OLD, ASSIGNMENTS_NEW, "the assignments command")
    patched = splice(patched, MISSING_OLD, MISSING_NEW, "the missed list")
    patched = splice(patched, MISSING_LINES_OLD, MISSING_LINES_NEW, "the missed lines")
    patched = splice(patched, SUBMITTED_OLD, SUBMITTED_NEW, "the submitted phrases")

    COMMANDS.write_text(patched, encoding="utf-8", newline="")
    print("patched", COMMANDS)
    return 0


if __name__ == "__main__":
    sys.exit(main())
