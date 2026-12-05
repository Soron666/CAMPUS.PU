"""A thin reading does not replace a whole one.

The classroom is read live, and the reading is not always whole.  The
cards sometimes come back empty, and the stream sometimes comes back
with the newest post and none of its words.  Such a reading was written
over the copy that held the courses and the teacher's posts -- so the
copy held nothing, and the answer to "what do I need to include in the
assignment on Pathao's web technologies" was built on a classroom with
one post and no words in it.  The model read it, found nothing that
answered the question, and said so.

So a reading is **weighed** before it is kept: the courses, the
assignments, the posts, and the words in them.  A reading that weighs
less than the copy already kept is not kept, and the copy is used
instead -- and the student is told they are reading an older one.

    C:\\Python314\\python.exe diagnostics\\_patch_the_thin_reading_is_not_kept.py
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

    # -- 1. the weight of a reading ---------------------------------------
    splice(
        personal,
        '''@dataclass
class PersonalSource:
''',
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


@dataclass
class PersonalSource:
''',
        why="the weight of a classroom reading",
    )

    # -- 2. the reading is not kept when it is thinner ---------------------
    splice(
        personal,
        '''    def _classroom_in_a_browser(self, session: Any) -> dict[str, Any] | None:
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
        """

        return _reading_weight(fresh) < _reading_weight(kept)

    def _classroom_in_a_browser(self, session: Any) -> dict[str, Any] | None:
''',
        why="a thinner reading is recognised",
    )

    splice(
        personal,
        '''        try:
            self.store.set_record(self.user, "classroom", payload)
        except Exception:  # noqa: BLE001 - a record that cannot be cached is still usable
            pass
        return payload

    def _course_named(self) -> str:
''',
        '''        kept = self._cached_record("classroom", max_age=None) or {}
        if self._reading_is_thinner(payload, kept):
            self._notes.append(
                "Google Classroom was read, but the reading came back "
                "thinner than the one already kept, so the kept reading is "
                "used instead."
            )
            return None
        try:
            self.store.set_record(self.user, "classroom", payload)
        except Exception:  # noqa: BLE001 - a record that cannot be cached is still usable
            pass
        return payload

    def _course_named(self) -> str:
''',
        why="a thin reading is not written over a whole one (the browser)",
    )

    splice(
        personal,
        '''        payload = {"courses": courses, "_fetched_at": time.time()}
        try:
            self.store.set_record(self.user, "classroom", payload)
        except Exception:  # noqa: BLE001 - a record that cannot be cached is still usable
            pass
        return payload
''',
        '''        payload = {"courses": courses, "_fetched_at": time.time()}
        kept = self._cached_record("classroom", max_age=None) or {}
        if self._reading_is_thinner(payload, kept):
            self._notes.append(
                "Google Classroom was read, but the reading came back "
                "thinner than the one already kept, so the kept reading is "
                "used instead."
            )
            return None
        try:
            self.store.set_record(self.user, "classroom", payload)
        except Exception:  # noqa: BLE001 - a record that cannot be cached is still usable
            pass
        return payload
''',
        why="a thin reading is not written over a whole one (the API)",
    )

    # -- 3. the student is told what they are reading ----------------------
    splice(
        personal,
        '''        if older:
            context.notes.append(
                "Your Google Classroom could not be read just now, so what "
                "follows is an older reading of it."
            )
''',
        '''        if older:
            context.notes.append(
                "Your Google Classroom could not be read just now, or came "
                "back thinner than the reading kept, so what follows is an "
                "older reading of it."
            )
''',
        why="the note says the reading is an older one",
    )

    print("done")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
