"""Teach the reader what a file is when its name does not say.

Two faults, both of them the same fault seen from two sides:

1. **A file that arrived without a name of its own was read as text.**
   The bridge wrote it with no extension, so the reader -- which works
   out what a file is from its extension -- found nothing to go on, fell
   back to "plain text", and read a voice note as a page of noise.  That
   noise was then saved into the corpus as the student's own material.

2. **A mime type was asked for an extension with the function that asks
   a file name.**  "application/pdf" has no dot in it and no extension at
   all, so the extension was always lost.

The fix is on both sides: the bridge writes the extension it knows, and
the reader knows the types that have no words in them -- a voice note
and a video are kept, but they are not read as if they were text.

The three files are LF.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MEDIA = ROOT / "campus_pu" / "integrations" / "media.py"
MEMORY = ROOT / "campus_pu" / "media_memory.py"
REFRESH = ROOT / "campus_pu" / "refresh.py"


def splice(text: str, old: str, new: str, what: str) -> str:
    """Replace one block of a file, once, and say if it was already there."""

    if new in text:
        print(f"  {what}: already done")
        return text
    if old not in text:
        raise SystemExit(f"  {what}: the block to replace was not found")
    print(f"  {what}: patched")
    return text.replace(old, new, 1)


def write(path: Path, text: str) -> None:
    """Write a file with the line endings it is written in (LF)."""

    if "\r\n" in text:
        print(f"  {path.name}: the line endings are made LF")
        text = text.replace("\r\n", "\n")
    path.write_text(text, encoding="utf-8", newline="\n")
    print(f"  {path.name} written")


def patch_media() -> None:
    text = MEDIA.read_text(encoding="utf-8")

    text = splice(
        text,
        """_DOCUMENT = {".docx", ".doc"}
_TEXT = {".txt", ".md", ".markdown", ".rtf"}""",
        """_DOCUMENT = {".docx", ".doc"}
_TEXT = {".txt", ".md", ".markdown", ".rtf"}
#: The kinds of file that have no words in them for the reader to find.
#: They are kept -- the student sent them and they are theirs -- but
#: they are never read as if they were text.
_AUDIO = {".ogg", ".opus", ".mp3", ".m4a", ".aac", ".amr", ".wav"}
_VIDEO = {".mp4", ".3gp", ".mov", ".webm", ".mkv"}""",
        "the kinds of file without words",
    )

    text = splice(
        text,
        """    "text/plain": "text",
}""",
        """    "text/plain": "text",
    "audio/ogg": "audio",
    "audio/opus": "audio",
    "audio/mpeg": "audio",
    "audio/mp4": "audio",
    "audio/aac": "audio",
    "audio/amr": "audio",
    "video/mp4": "video",
    "video/3gpp": "video",
    "video/quicktime": "video",
}

#: The extension a mime type stands for.
#:
#: A mime type is not a file name -- "application/pdf" has no dot in it
#: and no extension at all -- so the extension has to be looked up.
_MIME_EXTENSIONS = {
    "application/pdf": ".pdf",
    "application/msword": ".doc",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": ".docx",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": ".xlsx",
    "application/vnd.ms-excel": ".xls",
    "text/csv": ".csv",
    "text/plain": ".txt",
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "image/gif": ".gif",
    "image/bmp": ".bmp",
    "audio/ogg": ".ogg",
    "audio/opus": ".opus",
    "audio/mpeg": ".mp3",
    "audio/mp4": ".m4a",
    "audio/aac": ".aac",
    "audio/amr": ".amr",
    "video/mp4": ".mp4",
}""",
        "the mime types",
    )

    text = splice(
        text,
        """    if suffix in _TEXT:
        return "text"
    mime = str(media_type or "").split(";")[0].strip().lower()
    return _MIME_KINDS.get(mime, "unknown")""",
        """    if suffix in _TEXT:
        return "text"
    if suffix in _AUDIO:
        return "audio"
    if suffix in _VIDEO:
        return "video"
    mime = str(media_type or "").split(";")[0].strip().lower()
    return _MIME_KINDS.get(mime, "unknown")""",
        "what kind of file this is",
    )

    text = splice(
        text,
        """    if kind == "unknown":""",
        """    if kind in ("audio", "video"):
        # A voice note and a video have no words in them for the reader
        # to find.  Reading a sound as text does not produce text: it
        # produces noise, and noise that is saved into the corpus is
        # noise that answers questions later on.
        document.note = (
            "That is a voice note. I keep it as it arrived, but there are "
            "no words in it for me to read."
            if kind == "audio"
            else "That is a video. I keep it as it arrived, but there are "
            "no words in it for me to read."
        )
        return document

    if kind == "unknown":""",
        "a file without words",
    )

    text = splice(
        text,
        """def read_media_dir(
    directory: str | os.PathLike[str],
    *,
    max_chars: int = DEFAULT_MAX_CHARS,
) -> list[MediaDocument]:""",
        """def read_media_dir(
    directory: str | os.PathLike[str],
    *,
    max_chars: int = DEFAULT_MAX_CHARS,
    types: dict[str, str] | None = None,
) -> list[MediaDocument]:""",
        "the reader of a whole folder",
    )

    text = splice(
        text,
        """    folder = Path(directory)
    if not folder.is_dir():
        return []
    found: list[MediaDocument] = []
    for entry in sorted(folder.iterdir()):
        if not entry.is_file():
            continue
        try:
            found.append(read_media(entry, max_chars=max_chars))
        except FileNotFoundError:
            continue
        except Exception as error:  # noqa: BLE001 - one bad file must not stop the rest
            found.append(
                MediaDocument(
                    path=str(entry),
                    name=entry.name,
                    kind=media_kind(entry.name),
                    size=entry.stat().st_size if entry.exists() else 0,
                    note=f"I could not read the file: {error}",
                )
            )
    return found""",
        """    folder = Path(directory)
    if not folder.is_dir():
        return []
    found: list[MediaDocument] = []
    for entry in sorted(folder.iterdir()):
        if not entry.is_file():
            continue
        # The type the file arrived as, when the name does not say it.
        hint = str((types or {}).get(entry.name, "") or "")
        try:
            found.append(read_media(entry, max_chars=max_chars, media_type=hint))
        except FileNotFoundError:
            continue
        except Exception as error:  # noqa: BLE001 - one bad file must not stop the rest
            found.append(
                MediaDocument(
                    path=str(entry),
                    name=entry.name,
                    kind=media_kind(entry.name, hint),
                    size=entry.stat().st_size if entry.exists() else 0,
                    note=f"I could not read the file: {error}",
                )
            )
    return found""",
        "the reader of a whole folder",
    )

    text = splice(
        text,
        """        "document": "A document",
        "text": "A text file",
    }""",
        """        "document": "A document",
        "text": "A text file",
        "audio": "A voice note",
        "video": "A video",
    }""",
        "the sentence about a file",
    )

    text = splice(
        text,
        """    known = _PDF | _IMAGE | _SHEET | _DOCUMENT | _TEXT
    if suffix not in known:
        suffix = Path(media_type).suffix.lower() if media_type else ""
        if suffix not in known:
            suffix = ""
    return f"{stem}{suffix}\"""",
        """    known = _PDF | _IMAGE | _SHEET | _DOCUMENT | _TEXT | _AUDIO | _VIDEO
    if suffix not in known:
        mime = str(media_type or "").split(";")[0].strip().lower()
        suffix = _MIME_EXTENSIONS.get(mime, "")
    return f"{stem}{suffix}\"""",
        "the safe name of a file",
    )

    write(MEDIA, text)


def patch_memory() -> None:
    text = MEMORY.read_text(encoding="utf-8")

    text = splice(
        text,
        """def remember_arrived(
    settings: Any,
    directory: str | Path,
    *,
    source: str = "the student's linked phone",
) -> list[dict[str, Any]]:""",
        """def remember_arrived(
    settings: Any,
    directory: str | Path,
    *,
    source: str = "the student's linked phone",
    types: dict[str, str] | None = None,
) -> list[dict[str, Any]]:""",
        "the reader of what arrived",
    )

    text = splice(
        text,
        """        try:
            document = media_api.read_media(entry)
        except Exception as error:  # noqa: BLE001 - one bad file must not stop the rest
            results.append(
                {
                    "name": entry.name,
                    "kind": media_api.media_kind(entry.name),""",
        """        # The type the file arrived as, when its name does not say it.
        hint = str((types or {}).get(entry.name, "") or "")
        try:
            document = media_api.read_media(entry, media_type=hint)
        except Exception as error:  # noqa: BLE001 - one bad file must not stop the rest
            results.append(
                {
                    "name": entry.name,
                    "kind": media_api.media_kind(entry.name, hint),""",
        "the type of a file",
    )

    write(MEMORY, text)


def patch_refresh() -> None:
    text = REFRESH.read_text(encoding="utf-8")

    text = splice(
        text,
        """            self._download_pending_media(user, directory)
            from . import media_memory

            return media_memory.remember_arrived(self.settings, directory)""",
        """            self._download_pending_media(user, directory)
            from . import media_memory

            return media_memory.remember_arrived(
                self.settings, directory, types=self._media_types()
            )""",
        "the refresher",
    )

    text = splice(
        text,
        """    def _download_pending_media(self, user: Any, directory: Any) -> int:""",
        """    def _media_types(self) -> dict[str, str]:
        \"\"\"What each file that arrived was, by the name it arrived under.

        A file that came on a phone often has no name of its own, and a
        name with no extension says nothing about what the file is.  The
        bridge was told, so the bridge's own record is asked -- the type
        it was given is the type the file is read as.
        \"\"\"

        link = self.whatsapp_link
        if link is None:
            return {}
        found: dict[str, str] = {}
        try:
            messages = link.all_messages()
        except Exception:  # noqa: BLE001 - the phone is optional
            return {}
        for message in messages or []:
            if not isinstance(message, dict):
                continue
            name = str(message.get("media_name") or "")
            mime = str(message.get("media_type") or "")
            if name and mime:
                found[name] = mime
        return found

    def _download_pending_media(self, user: Any, directory: Any) -> int:""",
        "the types of the files",
    )

    write(REFRESH, text)


def main() -> int:
    print("media.py:")
    patch_media()
    print("media_memory.py:")
    patch_memory()
    print("refresh.py:")
    patch_refresh()
    return 0


if __name__ == "__main__":
    sys.exit(main())
