"""Two copies of the same sheet, and the row of the second one.

The teacher posts a marks sheet, and posts it again after a mark is
filled in.  Both copies are in the phone, and both carry the student's
own row -- but the row of the first copy stops before the mark and the
row of the second one carries it.

The join by id was made **one document at a time**, so it found the row
of whichever copy came first in the ranking and stopped there.  The
unfinished row of the first copy was then the answer, and the student
was told their mark with nothing after it.

So the row is now looked for in **every** document that holds the
question, and the row that stops early is left out: a row that is the
beginning of another row is that row before it was filled in.

Usage:
    python diagnostics/_patch_the_row_of_the_second_copy.py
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
        """        named = course_codes_in(prepared.question)
        for entries in candidates:
            if not _document_covers(
                tokens,
                entries,
                groups,
                threshold=self.settings.refuse_min_coverage,
            ):
                continue
            # The student's own row comes first, in a marks sheet as
            # much as in a schedule.  A sheet holds a row for every
            # student of the class, and the register cannot say which of
            # those rows is the student's -- but the student's id can,
            # because the sheet prints it beside every row.
            #
            # It is read only for a question about a mark: a question
            # about what the teacher said is answered by what the
            # teacher said.
            if "results" in (getattr(prepared, "topics", None) or []):
                own_row = self._the_student_s_own_row(
                    entries,
                    str(getattr(prepared, "student_id", "") or ""),
                    code=named[0] if named else "",
                )
                if own_row is not None:
                    position, hit, block = own_row
                    return hit, position, [block], True
            # A course in the question pins the row.  The student's own""",
        """        named = course_codes_in(prepared.question)
        # The documents that hold the question.  A row that carries one
        # word of it is not an answer to it.
        covered = [
            entries
            for entries in candidates
            if _document_covers(
                tokens,
                entries,
                groups,
                threshold=self.settings.refuse_min_coverage,
            )
        ]
        # The student's own row comes first, in a marks sheet as much as
        # in a schedule.  A sheet holds a row for every student of the
        # class, and the register cannot say which of those rows is the
        # student's -- but the student's id can, because the sheet prints
        # it beside every row.
        #
        # It is looked for in **every** document that holds the question,
        # and not in one at a time.  Two copies of the same sheet are
        # often in the phone -- the teacher posts it, and posts it again
        # after a mark is filled in -- and the row of the first copy
        # stops before the mark while the row of the second one carries
        # it.  A row that stops early is the same row before it was
        # filled in, so it is left out.
        #
        # It is read only for a question about a mark: a question about
        # what the teacher said is answered by what the teacher said.
        if "results" in (getattr(prepared, "topics", None) or []):
            own_row = self._the_student_s_own_row(
                [
                    (position, hit)
                    for entries in covered
                    for position, hit in entries
                ],
                str(getattr(prepared, "student_id", "") or ""),
                code=named[0] if named else "",
            )
            if own_row is not None:
                position, hit, block = own_row
                return hit, position, [block], True
        for entries in covered:
            # A course in the question pins the row.  The student's own""",
        "the row of the second copy is found",
    )

    print("done")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
