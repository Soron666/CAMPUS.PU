"""The document has to hold the question, in the words the corpus uses.

The third case of the supplied passage -- "the question is about
something in it" -- checks that the document holds the question's words
before any of its rows are quoted.  "my marks 403" holds no document
that says "403": the teacher's sheet writes "CSE403-17 ..." on every
row, and "403" is not a word in it.  So the check was made in the
student's spelling instead of the corpus's, and the sheet was skipped
before the student's own row could be found in it.

The **name** of the document is still read in the student's own words:
whether the student is pointing at a document is the student's call,
and "my marks 403" points at a mark, not at a file.

Usage:
    python diagnostics/_patch_the_document_holds_the_question.py
"""

from __future__ import annotations

import pathlib
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = pathlib.Path(__file__).resolve().parents[1]


def splice(path: pathlib.Path, old: str, new: str, marker: str) -> None:
    """Put ``new`` in place of ``old``, keeping the file's own line endings."""

    raw = path.read_bytes()
    eol = b"\r\n" if b"\r\n" in raw else b"\n"
    old_bytes = old.replace("\n", eol.decode()).encode("utf-8")
    new_bytes = new.replace("\n", eol.decode()).encode("utf-8")
    if old_bytes not in raw:
        if new_bytes in raw:
            print(f"  already done: {path.name} ({marker})")
            return
        raise SystemExit(f"the text to replace is not in {path.name} ({marker})")
    path.write_bytes(raw.replace(old_bytes, new_bytes, 1))
    print(f"  patched: {path.name} ({marker})")


def main() -> int:
    answerer = ROOT / "campus_pu" / "grounding" / "answerer.py"

    splice(
        answerer,
        """        tokens = [
            token
            for token in content_tokens(prepared.question)
            if len(token) >= 3
            # A question word says how the question is put, not what it
            # is about, and no document answers "how much".
            and token not in bilingual.QUESTION_WORDS
        ]
        if not tokens:
            return None""",
        """        # The question as the **corpus** writes it.  A course named by
        # its number alone is written with its code -- "my marks 403" is
        # "my marks CSE403" -- and the sheet says "CSE403-17 ..." on
        # every row, so the document holds the question only when the
        # question is asked in the words the document uses.
        asked = prepared.question
        named_course = str(getattr(prepared, "named_course", "") or "")
        if named_course:
            from .. import personal as personal_layer

            asked = personal_layer.with_the_course_named(asked, named_course)

        tokens = [
            token
            for token in content_tokens(asked)
            if len(token) >= 3
            # A question word says how the question is put, not what it
            # is about, and no document answers "how much".
            and token not in bilingual.QUESTION_WORDS
        ]
        if not tokens:
            return None""",
        "the document holds the question",
    )

    print("done")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
