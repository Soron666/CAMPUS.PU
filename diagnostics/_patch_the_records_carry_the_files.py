"""The files that arrived are part of what the student has missed.

A file that came to the phone is a notice as often as it is a picture:
the teacher's marks sheet, the exam notice, the room change.  The
records carried the messages and the class links, and not the files,
so the answer could not say that a file had arrived.

Usage:
    python diagnostics/_patch_the_records_carry_the_files.py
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

    splice(
        personal,
        """        records.class_links = [
            link
            for link in (record.get("class_links") or [])
            if isinstance(link, dict) and link.get("url")
        ]""",
        """        records.class_links = [
            link
            for link in (record.get("class_links") or [])
            if isinstance(link, dict) and link.get("url")
        ]
        # The files that arrived on the phone.  A file is a notice as
        # often as it is a picture, and a student who asks what they
        # have missed has to be told that one has come.
        records.media = [
            item
            for item in (record.get("media") or [])
            if isinstance(item, dict) and item.get("name")
        ]""",
        "the records carry the files",
    )

    print("done")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
