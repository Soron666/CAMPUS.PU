"""The student's own row is the passage, and the record says where the grade is.

"my marks 403" was answered with the passage from the student's own
document quoted instead -- because the model, shown six passages of two
copies of the teacher's sheet, quoted the *name* of the file or refused
outright.

Two things were in the way.

**The record's own sentence.** "Your SIMS transcript holds no grade for
CSE403" reads as the answer to a question about the student's mark, and
the model believed it: it was shown the student's own row with the mark
in it and still said the sources did not answer. The sentence now says
**yet**, and says why: a course of the running semester has its marks
given in a sheet before they are entered in the transcript.

**The passages.** The sheet holds a row for every student of the class,
and the model had to pick one out of thirty -- from two copies of the
same sheet, one of them posted before the mark was written in. So for a
question about the student's own mark in a course the question names,
the passage shown is that row, under the name of the document it came
from. The row is in the passage, so the citation still points at the
file, and the rest of the sheet was never about the student.

Usage:
    python diagnostics/_patch_the_row_is_the_passage.py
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
    personal = ROOT / "campus_pu" / "personal.py"
    answerer = ROOT / "campus_pu" / "grounding" / "answerer.py"

    # -- personal.py: the record says where the grade is ------------------
    splice(
        personal,
        """                lines.append(
                    f"Your SIMS transcript holds no grade for {course.code}."
                )
                if course.semester:
                    lines.append(
                        f"The register shows {course.code} for {course.semester}, "
                        f"and no grade has been entered for it in the transcript."
                    )""",
        """                # The wording says where the grade is **not** and why.
                # "Your SIMS transcript holds no grade for CSE403" reads as
                # the answer to a question about the student's mark -- and
                # the model believed it: it was shown the student's own
                # row with the mark in it and still said the sources did
                # not answer. So the sentence says **yet**, and says why:
                # a course of the running semester has its marks given in
                # a sheet before they are entered in the transcript.
                lines.append(
                    f"Your SIMS transcript holds no grade for {course.code} yet."
                )
                if course.semester:
                    lines.append(
                        f"The register shows {course.code} for {course.semester} "
                        f"-- a course of the running semester, whose marks are "
                        f"usually given in a sheet before they are entered in "
                        f"the transcript."
                    )""",
        "the record says where the grade is",
    )

    # -- answerer.py: the row is the passage -----------------------------
    splice(
        answerer,
        """        labelled: list[tuple[str, str]] = []
        source_map: dict[str, str] = {}
        source_payloads: list[dict[str, Any]] = []""",
        """        # The student's own row in a sheet is the answer to a question
        # about their own mark -- and the rest of the sheet is noise.  It
        # holds a row for every student of the class, and the model had to
        # pick one out of thirty: from **two copies** of the same sheet,
        # one of them posted before the mark was written in.  So it
        # quoted the name of the file, or it refused.
        #
        # So for a question about the student's own mark in a course the
        # question names, the passage shown is that row, under the name of
        # the document it came from.  The row is in the passage, so the
        # citation still points at the file, and the rest of the sheet was
        # never about the student.
        own_row_hit: SearchHit | None = None
        own_row_block = ""
        if (
            personal_question
            and "results" in topics
            and named_course
            and str(getattr(personal, "student_id", "") or "")
        ):
            found = self._the_student_s_own_row(
                [(position, hit) for position, hit in enumerate(hits)],
                str(getattr(personal, "student_id", "") or ""),
                code=named_course,
            )
            if found is not None:
                _, own_row_hit, own_row_block = found
                hits = [own_row_hit]

        labelled: list[tuple[str, str]] = []
        source_map: dict[str, str] = {}
        source_payloads: list[dict[str, Any]] = []""",
        "the row is the passage",
    )

    splice(
        answerer,
        """        corpus_bodies: list[tuple[str, str, Any]] = []
        for position, hit in enumerate(hits, start=1):
            corpus_bodies.append((f"S{position}", _source_body(hit), hit))""",
        """        corpus_bodies: list[tuple[str, str, Any]] = []
        for position, hit in enumerate(hits, start=1):
            body = _source_body(hit)
            if own_row_hit is not None and hit.chunk.chunk_id == own_row_hit.chunk.chunk_id:
                # The title is what makes the passage answerable -- "my
                # marks" is a question about a file -- and the row is what
                # the file says.  Both, and nothing else.
                body = f"{hit.chunk.title}\\n{own_row_block}".strip()
            corpus_bodies.append((f"S{position}", body, hit))""",
        "the passage holds the row",
    )

    print("done")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
