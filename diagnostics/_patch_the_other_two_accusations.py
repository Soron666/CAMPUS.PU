"""Two more places that said "you have not turned this in" without knowing.

The triage and the surprise both read an empty state as "not handed in",
so both could tell the student they had not handed in work they had
handed in.  A quiet record is not a saying that the student did nothing,
and both places now say which of the two they are looking at.

This patch is atomic per file: if any ``old`` string is missing, the
file is not written.

Usage:
    python diagnostics/_patch_the_other_two_accusations.py
"""

from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
IMPORTANT = ROOT / "campus_pu" / "important.py"
SURPRISE = ROOT / "campus_pu" / "surprise.py"

NL = "\r\n"
#: ``important.py`` is the one file in this corner of the project that is
#: written with LF endings, and a patch that cannot match its bytes is a
#: patch that changes nothing.
NL_LF = "\n"


def lines(*parts: str) -> str:
    """The parts as one CRLF block."""

    return NL.join(parts)


IMPORTANT_IMPORT_OLD = "from .commands import is_assignment"
IMPORTANT_IMPORT_NEW = "from .commands import is_assignment, state_is_unknown"

SURPRISE_IMPORT_OLD = "from .commands import is_turned_in"
SURPRISE_IMPORT_NEW = "from .commands import is_turned_in, state_is_unknown"

IMPORTANT_OLD = lines(
    "            if date is not None and not _turned_in(work):",
    "                days = (date - now).days",
    "                if days < 0:",
    "                    score += 8",
    '                    reasons.append("it is past its due date and has not been turned in")',
    "                elif days <= SOON_DAYS:",
    "                    score += 6",
    '                    reasons.append("it is due soon and has not been turned in")',
).replace(NL, NL_LF)

IMPORTANT_NEW = lines(
    "            if date is not None and not _turned_in(work):",
    "                days = (date - now).days",
    "                # The reason says what is known.  A record that says",
    "                # nothing about the state is not a record that says",
    "                # the student did nothing, and the reason is read to",
    "                # the student as it stands.",
    "                unknown = state_is_unknown(work)",
    "                if days < 0:",
    "                    score += 8",
    "                    if unknown:",
    "                        reasons.append(",
    '                            "it is past its due date, and the classroom does not say "',
    '                            "whether it has been turned in"',
    "                        )",
    "                    else:",
    "                        reasons.append(",
    '                            "it is past its due date and has not been turned in"',
    "                        )",
    "                elif days <= SOON_DAYS:",
    "                    score += 6",
    "                    if unknown:",
    "                        reasons.append(",
    '                            "it is due soon, and the classroom does not say whether "',
    '                            "it has been turned in"',
    "                        )",
    "                    else:",
    "                        reasons.append(",
    '                            "it is due soon and has not been turned in"',
    "                        )",
).replace(NL, NL_LF)

SURPRISE_OLD = lines(
    "    soon: list[str] = []",
    "    for course in courses or []:",
    '        for work in course.get("assignments") or []:',
    '            title = str(work.get("title") or "").strip()',
    '            due = str(work.get("due") or "").strip()',
    "            if not title or not due:",
    "                continue",
    "            if is_turned_in(work):",
    "                continue",
    '            course_name = str(course.get("name") or "").strip()',
    '            soon.append(f"- {course_name} — {title} (due {due[:10]})")',
    "    if not soon:",
    "        return None",
    '    listed = "\\n".join(soon[:4])',
    '    more = "" if len(soon) <= 4 else f"\\n\\n...and {len(soon) - 4} more."',
    "    return Surprise(",
    '        kind="plan",',
    '        title="I made you a list",',
    "        text=(",
    '            "You have not turned in these yet, so I wrote them down for you:\\n\\n"',
    '            f"{listed}{more}"',
    "        ),",
    '        why="from the coursework in your own classrooms",',
    "    )",
)

SURPRISE_NEW = lines(
    "    soon: list[str] = []",
    "    quiet: list[str] = []",
    "    for course in courses or []:",
    '        for work in course.get("assignments") or []:',
    '            title = str(work.get("title") or "").strip()',
    '            due = str(work.get("due") or "").strip()',
    "            if not title or not due:",
    "                continue",
    "            if is_turned_in(work):",
    "                continue",
    '            course_name = str(course.get("name") or "").strip()',
    '            line = f"- {course_name} — {title} (due {due[:10]})"',
    "            # The classroom says nothing about this one, so it is not",
    "            # said that the student has not handed it in.",
    "            if state_is_unknown(work):",
    "                quiet.append(line)",
    "            else:",
    "                soon.append(line)",
    "    if not soon and not quiet:",
    "        return None",
    "    parts: list[str] = []",
    "    if soon:",
    "        parts.append(",
    '            "You have not turned in these yet, so I wrote them down for you:"',
    "        )",
    '        parts.append("\\n".join(soon[:4]))',
    "        if len(soon) > 4:",
    '            parts.append(f"...and {len(soon) - 4} more.")',
    "    if quiet:",
    "        parts.append(",
    '            "The classroom does not say whether these are handed in, so I "',
    '            "wrote them down for you:"',
    "        )",
    '        parts.append("\\n".join(quiet[:4]))',
    "        if len(quiet) > 4:",
    '            parts.append(f"...and {len(quiet) - 4} more.")',
    "    return Surprise(",
    '        kind="plan",',
    '        title="I made you a list",',
    '        text="\\n\\n".join(parts),',
    '        why="from the coursework in your own classrooms",',
    "    )",
)


def splice(text: str, old: str, new: str, label: str) -> str:
    """Replace one block, or refuse the whole file."""

    if old not in text:
        raise SystemExit(f"the {label} is not in the file -- nothing was written")
    return text.replace(old, new, 1)


def main() -> int:
    if "state_is_unknown" not in IMPORTANT.read_text(encoding="utf-8"):
        patched = IMPORTANT.read_text(encoding="utf-8", newline="")
        patched = splice(
            patched, IMPORTANT_IMPORT_OLD, IMPORTANT_IMPORT_NEW, "the import in the triage"
        )
        patched = splice(patched, IMPORTANT_OLD, IMPORTANT_NEW, "the triage reason")
        IMPORTANT.write_text(patched, encoding="utf-8", newline="")
        print("patched", IMPORTANT)
    else:
        print("the triage already knows an unknown state")

    if "state_is_unknown" not in SURPRISE.read_text(encoding="utf-8"):
        patched = SURPRISE.read_text(encoding="utf-8", newline="")
        patched = splice(
            patched, SURPRISE_IMPORT_OLD, SURPRISE_IMPORT_NEW, "the import in the surprise"
        )
        patched = splice(patched, SURPRISE_OLD, SURPRISE_NEW, "the surprise list")
        SURPRISE.write_text(patched, encoding="utf-8", newline="")
        print("patched", SURPRISE)
    else:
        print("the surprise already knows an unknown state")
    return 0


if __name__ == "__main__":
    sys.exit(main())
