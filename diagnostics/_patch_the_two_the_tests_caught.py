"""Two things the tests caught, and the way round them.

* An unread group was dropped from the answer to "what have I missed"
  when there was nothing else to say.  The count of what is unread is
  part of what the student has missed, and the answer says so.

* A file that was read on an earlier pass was put back into the list
  ``remember_arrived`` returns, and that list means "what arrived just
  now".  So the file goes back into the record by another road: a
  function that reads the file back out of the document it was saved
  as, without reading the file again.

Usage:
    python diagnostics/_patch_the_two_the_tests_caught.py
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
    if raw.count(old_bytes) > 1:
        raise SystemExit(f"the text to replace is not unique in {path.name} ({marker})")
    path.write_bytes(raw.replace(old_bytes, new_bytes, 1))
    print(f"  patched: {path.name} ({marker})")


REMEMBERED = '''def remembered_files(
    settings: Any,
    directory: str | Path,
    *,
    types: dict[str, str] | None = None,
) -> list[dict[str, Any]]:
    """The files that were read on an earlier pass, read back.

    A file that was read is skipped by :func:`remember_arrived`, so it
    was never written into the record of the files on the phone -- and a
    student who asked what they had missed was not told about the marks
    sheet that was sitting in the folder.

    So it is read back out of the document it was saved as.  The file
    itself is not read a second time: the text comes out of the
    document, and the file is only looked at to see how big it is.
    """

    folder = Path(directory)
    if settings is None or not folder.is_dir():
        return []
    results: list[dict[str, Any]] = []
    for entry in sorted(folder.iterdir()):
        if not entry.is_file():
            continue
        text = remembered_text(settings, entry.name)
        if not text:
            continue
        try:
            size = entry.stat().st_size
        except OSError:
            size = 0
        results.append(
            {
                "name": entry.name,
                "kind": media_api.media_kind(
                    entry.name, (types or {}).get(entry.name, "")
                ),
                "size": size,
                "read": True,
                "saved": True,
                "note": "",
                "pages": 0,
                "text": text,
            }
        )
    return results


'''


def main() -> int:
    commands = ROOT / "campus_pu" / "commands.py"
    media = ROOT / "campus_pu" / "media_memory.py"
    refresh = ROOT / "campus_pu" / "refresh.py"

    # -- the unread count is part of what has been missed --------------------
    splice(
        commands,
        '''        text = _not_connected(records, "Google Classroom")
        if not text:
            text = (
                "Nothing is missing: every assignment in your classrooms has "
                "been turned in or graded, and nothing has arrived in your "
                "groups that you have not seen."
            )''',
        '''        text = _not_connected(records, "Google Classroom")
        if not text:
            unread = _unread_total(records)
            if unread:
                text = (
                    "Nothing is missing of the work: every assignment in your "
                    "classrooms has been turned in or graded.\\n\\n"
                    f"{unread} message(s) in your WhatsApp groups are still "
                    "unread."
                )
            else:
                text = (
                    "Nothing is missing: every assignment in your classrooms has "
                    "been turned in or graded, and nothing has arrived in your "
                    "groups that you have not seen."
                )''',
        "the unread count is not dropped",
    )

    # -- the file goes back into the record by another road -----------------
    splice(
        media,
        '''        if already_remembered(settings, entry.name, size):
            # The file was read on an earlier pass and saved as the
            # student's own material.  It is still a file that arrived,
            # and a student who asks what they have missed has to be
            # told about it -- so it is read back out of the document it
            # was saved as, and not read a second time.
            remembered = remembered_text(settings, entry.name)
            results.append(
                {
                    "name": entry.name,
                    "kind": media_api.media_kind(
                        entry.name, (types or {}).get(entry.name, "")
                    ),
                    "size": size,
                    "read": bool(remembered),
                    "saved": True,
                    "note": (
                        ""
                        if remembered
                        else "It is in your documents, but I could not read "
                        "what it says."
                    ),
                    "pages": 0,
                    "text": remembered,
                }
            )
            continue''',
        '''        if already_remembered(settings, entry.name, size):
            # The file was read on an earlier pass, so it is not read
            # again.  It is still a file that arrived, and it is put
            # back into the record by :func:`remembered_files`.
            continue''',
        "the file is not read again",
    )

    splice(
        media,
        '''def summarise(results: list[dict[str, Any]]) -> str:''',
        REMEMBERED + '''def summarise(results: list[dict[str, Any]]) -> str:''',
        "the files that were read earlier",
    )

    splice(
        media,
        '''__all__ = [
    "DOCUMENT_PREFIX",
    "RECORD_EXCERPT",
    "already_remembered",
    "document_name",
    "remember_arrived",
    "save_as_memory",
    "summarise",
]''',
        '''__all__ = [
    "DOCUMENT_PREFIX",
    "RECORD_EXCERPT",
    "already_remembered",
    "document_name",
    "remember_arrived",
    "remembered_files",
    "remembered_text",
    "save_as_memory",
    "summarise",
]''',
        "the new names are exported",
    )

    # -- and the record is given them ---------------------------------------
    splice(
        refresh,
        '''            return media_memory.remember_arrived(
                self.settings, directory, types=self._media_types()
            )''',
        '''            types = self._media_types()
            arrived = media_memory.remember_arrived(
                self.settings, directory, types=types
            )
            # The files that were read on an earlier pass are still files
            # that arrived, and the record has to hold them.
            arrived.extend(media_memory.remembered_files(self.settings, directory, types=types))
            return arrived''',
        "the record holds every file that arrived",
    )

    print("done")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
