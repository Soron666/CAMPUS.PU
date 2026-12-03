"""A label travels with the content it names.

The student's own WhatsApp document holds a message like this:

    **.** in *CSE401-19 (Software Engineering)*: @all CSE401/19
    Final Exam Suggestion

    # Software Architecture & Testing
    • What is Layered Architecture Pattern?
    ...

The label was one chunk and the list under it another, so "mid exam
suggestions" found the label and quoted it -- and the student was shown
the name of the thing and none of the thing.

So a chunk that is too short to stand on its own travels with the next
one.  A label is not a passage: the passage is the label *and* the list
it names.  The chunk is filed under the section of the list it names,
which is where it belongs, and the label chunk itself still stands on
its own, so the citation for it is still honest.

The change is small on purpose: a chunk that is long enough to carry
something of its own is left exactly as it was, so the documents that
have real sections -- the exam schedules, the syllabi -- do not move.

Usage:
    python diagnostics/_patch_a_label_travels_with_its_content.py
"""

from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
CHUNKER = ROOT / "campus_pu" / "corpus" / "chunker.py"

NL = "\r\n"
#: ``chunker.py`` is written with LF endings, and a patch that cannot
#: match its bytes is a patch that changes nothing.
NL_LF = "\n"


def lines(*parts: str) -> str:
    """The parts as one block, with the file's own endings."""

    return NL.join(parts)


OLD = lines(
    "            if location_changed:",
    "                # Location changed.  The buffer holds content from the",
    "                # *previous* location, so it is flushed under that old",
    "                # page/section before the location is switched.  Dropping it",
    "                # instead would silently delete every paragraph that sat",
    "                # before a section heading.",
    "                if buffer:",
    "                    flush()",
    '                    buffer = ""',
    "                page_no = page.page",
    "                section = page.section",
)

NEW = lines(
    "            if location_changed:",
    "                # Location changed.  The buffer holds content from the",
    "                # *previous* location, so it is flushed under that old",
    "                # page/section before the location is switched.  Dropping it",
    "                # instead would silently delete every paragraph that sat",
    "                # before a section heading.",
    "                if buffer:",
    "                    flush()",
    '                    buffer = ""',
    "                    # A chunk too short to stand on its own travels",
    "                    # with the next one.  A label -- \"Final Exam",
    "                    # Suggestion\" -- is not a passage: the passage is",
    "                    # the label *and* the list it names, and a question",
    "                    # about the suggestions found the label and quoted",
    "                    # it, so the student was shown the name of the thing",
    "                    # and none of the thing.",
    "                    #",
    "                    # Only a short chunk travels.  A chunk that carries",
    "                    # enough of its own is left alone, so the documents",
    "                    # with real sections do not move.",
    "                    if overlap > 0 and chunks:",
    "                        tail = _overlap_tail(chunks[-1].text, overlap)",
    "                        if len(tail) < overlap:",
    "                            buffer = tail",
    "                page_no = page.page",
    "                section = page.section",
)


def splice(text: str, old: str, new: str, label: str) -> str:
    """Replace one block, or refuse the whole file."""

    if old not in text:
        raise SystemExit(f"the {label} is not in the file -- nothing was written")
    return text.replace(old, new, 1)


def main() -> int:
    source = CHUNKER.read_text(encoding="utf-8", newline="")

    if "travels with the next one" in source:
        print("the label already travels with its content")
        return 0

    patched = splice(source, OLD.replace(NL, NL_LF), NEW.replace(NL, NL_LF), "the section change")

    CHUNKER.write_text(patched, encoding="utf-8", newline="")
    print("patched", CHUNKER)
    return 0


if __name__ == "__main__":
    sys.exit(main())
