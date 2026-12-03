"""Put the chunker back the way it was.

The label-travelling change filed a chunk's text under a section it was
not in, and a citation has to name the right place.  So the change is
undone here, and the label is put next to its content in the *hit list*
instead, where a chunk's own filing is not touched.

Usage:
    python diagnostics/_revert_the_label_travelling.py
"""

from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
CHUNKER = ROOT / "campus_pu" / "corpus" / "chunker.py"

ADDED = (
    "                    if overlap > 0 and chunks:\n"
    "                        tail = _overlap_tail(chunks[-1].text, overlap)\n"
    "                        if len(tail) < overlap:\n"
    "                            buffer = tail\n"
)

COMMENT = (
    "                    # A chunk too short to stand on its own travels\n"
    "                    # with the next one.  A label -- \"Final Exam\n"
    "                    # Suggestion\" -- is not a passage: the passage is\n"
    "                    # the label *and* the list it names, and a question\n"
    "                    # about the suggestions found the label and quoted\n"
    "                    # it, so the student was shown the name of the thing\n"
    "                    # and none of the thing.\n"
    "                    #\n"
    "                    # Only a short chunk travels.  A chunk that carries\n"
    "                    # enough of its own is left alone, so the documents\n"
    "                    # with real sections do not move.\n"
)


def main() -> int:
    source = CHUNKER.read_text(encoding="utf-8", newline="")

    if ADDED not in source:
        print("the chunker was already as it should be")
        return 0

    patched = source.replace(COMMENT + ADDED, "")
    CHUNKER.write_text(patched, encoding="utf-8", newline="")
    print("the chunker is back the way it was")
    return 0


if __name__ == "__main__":
    sys.exit(main())
