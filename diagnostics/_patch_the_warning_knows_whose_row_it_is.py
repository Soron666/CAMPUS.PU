"""A warning about another section, on a row that is the student's own.

The answer to "mid exam suggestions" quoted a message from the student's
own class group -- "CSE401-19" -- and then warned:

    Note: that row is another section of a course you do take -- your
    register has section 19.  So the time and the room in it are not
    yours.

The register says section 19, and the row says CSE401-19.  The row was
the student's own, and the warning was about nothing: there is no time
and no room in a WhatsApp message, and the section in it was theirs.

Two rules now:

* a row that names the student's own run of the course -- "CSE401-19"
  when the register says CSE401, section 19 -- is the student's own
  row, and no warning is put on it;
* a warning that says "the time and the room in it are not yours" is
  only about a row that has a time and a room.  A document that is not a
  schedule at all has nothing of that kind in it.

This patch is atomic per file: if any ``old`` string is missing, the
file is not written.

Usage:
    python diagnostics/_patch_the_warning_knows_whose_row_it_is.py
"""

from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
ANSWERER = ROOT / "campus_pu" / "grounding" / "answerer.py"

NL = "\r\n"


def lines(*parts: str) -> str:
    """The parts as one CRLF block."""

    return NL.join(parts)


WARN_OLD = lines(
    "        register = list(getattr(prepared, \"register\", None) or [])",
    "        quoted_codes = [code.upper() for code in course_codes_in(\" \".join(matched[:4]))]",
    "        warn = (not own) if register else (title in (prepared.not_theirs or set()))",
)

WARN_NEW = lines(
    "        register = list(getattr(prepared, \"register\", None) or [])",
    "        quoted_codes = [code.upper() for code in course_codes_in(\" \".join(matched[:4]))]",
    "        if register and not own:",
    "            # The row may name the student's own run of the course:",
    "            # \"CSE401-19\" is the student's own row when the register",
    "            # says they are in CSE401, section 19.  A warning that says",
    "            # \"that row is another section of a course you do take\" on",
    "            # the student's own row is a warning about nothing.",
    "            own = self._names_their_own_section(matched[:4], register)",
    "        warn = (not own) if register else (title in (prepared.not_theirs or set()))",
)

NOTE_OLD = lines(
    "                if own_section:",
    "                    note = (",
    '                        "\\n\\nNote: that row is another section of a course you "',
    '                        f"do take -- your register has section {own_section}. "',
    '                        "So the time and the room in it are not yours."',
    "                    )",
)

NOTE_NEW = lines(
    "                if own_section and self._holds_a_time_and_a_room(matched[:4]):",
    "                    note = (",
    '                        "\\n\\nNote: that row is another section of a course you "',
    '                        f"do take -- your register has section {own_section}. "',
    '                        "So the time and the room in it are not yours."',
    "                    )",
    "                elif own_section:",
    "                    # The row is a course the student takes, but it",
    "                    # is not a row with a time and a room in it -- a",
    "                    # message from a class group, a list of topics.",
    "                    # There is no exam time in it to be warned about.",
    "                    note = \"\"",
)

HELPER_OLD = lines(
    "    def _own_blocks(",
)

HELPER_NEW = lines(
    "    def _names_their_own_section(self, blocks: list[str], register: list[Any]) -> bool:",
    '        """Does this text name the student\'s own run of the course?',
    "",
    '        A row that says "CSE401-19" is the student\'s own row when the',
    "        register says they are in CSE401, section 19.  The section is",
    "        what makes a row theirs, and a row that carries it is not",
    "        somebody else's.",
    '        """',
    "",
    '        text = " ".join(blocks).upper()',
    "        if not text:",
    "            return False",
    "        for course in register:",
    '            code = str(getattr(course, "code", "") or "").upper()',
    '            section = str(getattr(course, "section", "") or "").strip()',
    "            if not code or not section:",
    "                continue",
    "            for separator in (\"-\", \"/\"):",
    "                if re.search(",
    '                    rf"{re.escape(code)}\\\\s*{re.escape(separator)}\\\\s*"',
    '                    rf"{re.escape(section)}\\\\b",',
    "                    text,",
    "                ):",
    "                    return True",
    "        return False",
    "",
    "    def _holds_a_time_and_a_room(self, blocks: list[str]) -> bool:",
    '        """Does this text hold a time and a room?',
    "",
    '        The warning says "the time and the room in it are not yours",',
    "        so it is only about a row that has a time and a room in it.",
    "        A message from a class group has neither, and warning about",
    "        the time and the room in it is warning about nothing.",
    '        """',
    "",
    '        text = " ".join(blocks)',
    "        if not text:",
    "            return False",
    "        has_time = bool(re.search(r\"\\\\d{1,2}:\\\\d{2}\\\\s*(AM|PM)\", text, re.I))",
    "        has_room = bool(re.search(r\"\\\\bRoom\\\\s*\\\\d+\", text, re.I))",
    "        return has_time and has_room",
    "",
    "    def _own_blocks(",
)


def splice(text: str, old: str, new: str, label: str) -> str:
    """Replace one block, or refuse the whole file."""

    if old not in text:
        raise SystemExit(f"the {label} is not in the file -- nothing was written")
    return text.replace(old, new, 1)


def main() -> int:
    source = ANSWERER.read_text(encoding="utf-8", newline="")

    if "_names_their_own_section" in source:
        print("the warning already knows whose row it is")
        return 0

    patched = splice(source, WARN_OLD, WARN_NEW, "the warning")
    patched = splice(patched, NOTE_OLD, NOTE_NEW, "the note")
    patched = splice(patched, HELPER_OLD, HELPER_NEW, "the helper")

    ANSWERER.write_text(patched, encoding="utf-8", newline="")
    print("patched", ANSWERER)
    return 0


if __name__ == "__main__":
    sys.exit(main())
