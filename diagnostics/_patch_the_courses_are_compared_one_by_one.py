"""The courses of a reading are compared one by one.

The reading that is refused was refused for the wrong reason.  A
question that names a course is answered out of that course, so a live
reading holds that one course and leaves the others alone -- and a
reading that holds one course is not a *thinner* reading than one that
holds two.  So the comparison was made course by course, and the note
that tells the student they are reading an older one stopped appearing
on every question.

What is still refused is a course that comes back with fewer
assignments, or with fewer words in its posts, than it had last time --
and a reading that comes back with nothing at all.

    C:\\Python314\\python.exe diagnostics\\_patch_the_courses_are_compared_one_by_one.py
"""

from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def splice(path: pathlib.Path, old: str, new: str, *, why: str) -> None:
    """Replace ``old`` with ``new``, in the file's own line endings."""

    data = path.read_bytes()
    text = data.decode("utf-8")
    eol = "\r\n" if "\r\n" in text else "\n"
    old_block = old.replace("\n", eol)
    new_block = new.replace("\n", eol)
    if old_block not in text:
        if new_block in text:
            print(f"  already done: {why}")
            return
        raise SystemExit(f"  NOT FOUND in {path.name}: {why}")
    if text.count(old_block) != 1:
        raise SystemExit(f"  ambiguous in {path.name}: {why}")
    path.write_bytes(text.replace(old_block, new_block).encode("utf-8"))
    print(f"  patched: {why}")


def main() -> int:
    personal = ROOT / "campus_pu" / "personal.py"

    splice(
        personal,
        '''def _reading_weight(record: dict[str, Any] | None) -> int:
    """How much a classroom reading holds.

    The classroom is read live, and the reading is not always whole: the
    cards sometimes come back empty, and the stream sometimes comes back
    with the newest post and none of its words.  So a reading is weighed
    -- the courses, the assignments, the posts, and the words in them --
    and a thin one can be recognised and refused.
    """

    total = 0
    for course in (record or {}).get("courses") or []:
        total += 100
        total += 10 * len(course.get("assignments") or [])
        for post in course.get("posts") or []:
            total += 10 + len(str(post.get("text") or "")) // 100
    return total
''',
        '''def _course_weight(course: dict[str, Any] | None) -> int:
    """How much one course of a reading holds."""

    total = 10 * len((course or {}).get("assignments") or [])
    for post in (course or {}).get("posts") or []:
        total += 10 + len(str(post.get("text") or "")) // 100
    return total


def _reading_weight(record: dict[str, Any] | None) -> int:
    """How much a classroom reading holds.

    The classroom is read live, and the reading is not always whole: the
    cards sometimes come back empty, and the stream sometimes comes back
    with the newest post and none of its words.  So a reading is weighed
    -- the courses, the assignments, the posts, and the words in them --
    and a thin one can be recognised and refused.
    """

    total = 0
    for course in (record or {}).get("courses") or []:
        total += 100
        total += _course_weight(course)
    return total
''',
        why="the weight of one course",
    )

    splice(
        personal,
        '''    def _reading_is_thinner(
        self, fresh: dict[str, Any] | None, kept: dict[str, Any] | None
    ) -> bool:
        """Is this reading thinner than the one already kept?

        A reading that holds less is not a newer truth, it is a worse
        reading.  Keeping it took away the courses and the teacher's
        posts the student still had, and the answer was then built on
        nothing: the model read the classroom, found no words that
        answered the question, and said the sources did not answer it.
        """

        return _reading_weight(fresh) < _reading_weight(kept)
''',
        '''    def _reading_is_thinner(
        self, fresh: dict[str, Any] | None, kept: dict[str, Any] | None
    ) -> bool:
        """Is this reading thinner than the one already kept?

        A reading that holds less is not a newer truth, it is a worse
        reading.  Keeping it took away the courses and the teacher's
        posts the student still had, and the answer was then built on
        nothing: the model read the classroom, found no words that
        answered the question, and said the sources did not answer it.

        **The courses are compared one by one.**  A question that names a
        course is answered out of that course, so a live reading holds
        that one course and leaves the others alone -- and that is not a
        thinner reading, it is a narrower one, and it is the newer
        truth.  What is thinner is a course that comes back with fewer
        assignments, or with fewer words in its posts, than it had last
        time -- and a reading that comes back with nothing at all.
        """

        kept_courses = {
            str(course.get("id") or ""): course
            for course in (kept or {}).get("courses") or []
            if str(course.get("id") or "")
        }
        if not kept_courses:
            # There is nothing to protect, so any reading is welcome.
            return False
        fresh_courses = [
            course
            for course in (fresh or {}).get("courses") or []
            if not course.get("skipped")
        ]
        if not fresh_courses:
            # Nothing came back, and there was something to lose.
            return True
        for course in fresh_courses:
            was = kept_courses.get(str(course.get("id") or ""))
            if was is None:
                continue
            if _course_weight(course) < _course_weight(was):
                return True
        return False
''',
        why="the courses of a reading are compared one by one",
    )

    print("done")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
