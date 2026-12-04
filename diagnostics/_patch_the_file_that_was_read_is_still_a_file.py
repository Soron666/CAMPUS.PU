"""A file that was read on an earlier pass is still a file that arrived.

The record of the files on the phone held five entries and not the two
marks sheets that were in the folder: a file that had already been read
and saved into the corpus was **skipped**, so it was never written into
the record.  So the answer to "what have I missed" did not mention the
marks sheet, and a file that arrived was not noticed as a file at all.

The fix is to read the file back out of the document it was saved as --
not to read it a second time, and not to read the file again -- and to
write it into the record all the same.

Usage:
    python diagnostics/_patch_the_file_that_was_read_is_still_a_file.py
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


HELPER = '''def remembered_text(settings: Any, name: str) -> str:
    """The text of a file that was read on an earlier pass.

    The file was saved as a document of the student's own material, and
    that document holds the text the file was read as.  It is read back
    out of it, so the file is in the record with what it says -- and the
    file itself is not read a second time.
    """

    try:
        from .knowledge import manual_dir

        path = manual_dir(settings) / "documents" / document_name(name)
        if not path.exists():
            return ""
        body = path.read_text(encoding="utf-8")
    except Exception:  # noqa: BLE001 - a file that cannot be read is not remembered
        return ""
    # The document is the file's own text with a heading and a
    # provenance note around it.  The text is what is between them.
    body = body.split("**Provenance:**")[0]
    paragraphs = body.split("\\n\\n")
    if len(paragraphs) < 3:
        return ""
    return "\\n\\n".join(paragraphs[2:]).strip()[:RECORD_EXCERPT]


'''


def main() -> int:
    media = ROOT / "campus_pu" / "media_memory.py"

    splice(
        media,
        '''def already_remembered(settings: Any, name: str, size: int) -> bool:''',
        HELPER + '''def already_remembered(settings: Any, name: str, size: int) -> bool:''',
        "the text of a file already read",
    )

    splice(
        media,
        '''        if already_remembered(settings, entry.name, size):
            continue''',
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
        "the file is still a file that arrived",
    )

    print("done")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
