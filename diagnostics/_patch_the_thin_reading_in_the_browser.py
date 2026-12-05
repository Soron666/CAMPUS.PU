"""The browser reading is weighed too.

The first patch of this pair went to the API reader and not to the
browser reader: the two end with the same three lines, and the anchor
that was meant to tell them apart -- the function that follows -- was
on the wrong side of them.  The browser is the reader this student
uses, so its reading is weighed as well.

    C:\\Python314\\python.exe diagnostics\\_patch_the_thin_reading_in_the_browser.py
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
        '''        self._keep_google_session(session)
        for course in payload.get("courses") or []:
            if course.get("error"):
                self._notes.append(
                    f"The coursework of {course.get('name', 'a course')} could "
                    f"not be read: {course['error']}"
                )
        try:
            self.store.set_record(self.user, "classroom", payload)
        except Exception:  # noqa: BLE001 - a record that cannot be cached is still usable
            pass
        return payload
''',
        '''        self._keep_google_session(session)
        for course in payload.get("courses") or []:
            if course.get("error"):
                self._notes.append(
                    f"The coursework of {course.get('name', 'a course')} could "
                    f"not be read: {course['error']}"
                )
        # A reading that holds less than the copy already kept is not a
        # newer truth, it is a worse reading.  Keeping it took away the
        # courses and the teacher's posts the student still had, and the
        # answer was then built on nothing.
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
        why="the browser reading is weighed before it is kept",
    )

    print("done")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
