"""Reading the files that arrive on WhatsApp.

A lot of what a university student is told arrives as a file rather than
as a message: the exam notice is a PDF, the marks sheet is a
spreadsheet, the noticeboard photo is a picture of a printed notice.
The assistant can read all of those -- the project already has a PDF
reader, a spreadsheet reader and an OCR stack for the corpus -- so the
only thing missing was a way to get from "a file arrived" to "here is
what it says".

That is this module.

The readers themselves are the corpus's own readers
(:func:`campus_pu.corpus.loaders.load_document`), because a document
read by the corpus loader and a document read by the assistant have to
come out the same way: the same page breaks, the same tables turned into
rows, the same OCR.  Reusing them is not tidiness, it is correctness.

Two things this module is careful about:

* **An empty read is not the same as an empty file.**  When a file
  cannot be read, the reason is written down and handed back.  A
  student who is told "that PDF is empty" when the truth is "that PDF
  is a scan and the OCR could not be installed" will never ask again.
* **A file is never read twice as long as it is.**  WhatsApp sends the
  same notice to every student in a group; each copy is a separate
  download, and the media directory grows fast.  The name is kept and a
  file that is already there is not written again.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

#: How much of a file is read.  A notice is a page; a marks sheet is a
#: sheet.  Nothing a student is sent needs a megabyte of text, and a
#: long document that is read whole is a document nobody can quote.
DEFAULT_MAX_CHARS = 40000

#: The kinds of file the assistant knows how to read.
_PDF = {".pdf"}
_IMAGE = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".tif", ".tiff"}
_SHEET = {".xlsx", ".xlsm", ".xls", ".csv"}
_DOCUMENT = {".docx", ".doc"}
_TEXT = {".txt", ".md", ".markdown", ".rtf"}
#: The kinds of file that have no words in them for the reader to find.
#: They are kept -- the student sent them and they are theirs -- but
#: they are never read as if they were text.
_AUDIO = {".ogg", ".opus", ".mp3", ".m4a", ".aac", ".amr", ".wav"}
_VIDEO = {".mp4", ".3gp", ".mov", ".webm", ".mkv"}

#: The mime types that say what a file is when its name does not.
_MIME_KINDS = {
    "application/pdf": "pdf",
    "image/png": "image",
    "image/jpeg": "image",
    "image/webp": "image",
    "image/bmp": "image",
    "image/gif": "image",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": "spreadsheet",
    "application/vnd.ms-excel": "spreadsheet",
    "text/csv": "spreadsheet",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "document",
    "application/msword": "document",
    "text/plain": "text",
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
}


@dataclass
class MediaDocument:
    """One file that arrived on WhatsApp, read into text."""

    path: str
    name: str
    kind: str
    media_type: str = ""
    size: int = 0
    text: str = ""
    pages: int = 0
    truncated: bool = False
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "name": self.name,
            "kind": self.kind,
            "media_type": self.media_type,
            "size": self.size,
            "text": self.text,
            "pages": self.pages,
            "truncated": self.truncated,
            "note": self.note,
        }


def media_kind(name: str, media_type: str = "") -> str:
    """What kind of file this is.

    The name is looked at first and the mime type second.  A name is
    what the student sees and what they recognise; a mime type is what
    the bridge happened to be told.  When they disagree the name wins,
    because the name is the one the student can check.
    """

    suffix = Path(str(name or "")).suffix.lower()
    if suffix in _PDF:
        return "pdf"
    if suffix in _IMAGE:
        return "image"
    if suffix in _SHEET:
        return "spreadsheet"
    if suffix in _DOCUMENT:
        return "document"
    if suffix in _TEXT:
        return "text"
    if suffix in _AUDIO:
        return "audio"
    if suffix in _VIDEO:
        return "video"
    mime = str(media_type or "").split(";")[0].strip().lower()
    return _MIME_KINDS.get(mime, "unknown")


def _read_text_file(path: Path) -> str:
    """Read a plain text file without ever failing on odd bytes."""

    raw = path.read_bytes()
    for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def read_media(
    path: str | os.PathLike[str],
    *,
    name: str = "",
    media_type: str = "",
    max_chars: int = DEFAULT_MAX_CHARS,
) -> MediaDocument:
    """Read one file into text.

    The file has to exist; a file that does not is a mistake worth
    raising.  A file that exists but cannot be read is **not** a
    mistake: it comes back with the reason in ``note``.
    """

    file_path = Path(path)
    if not file_path.exists():
        raise FileNotFoundError(f"there is no file at {file_path}")
    if not file_path.is_file():
        raise FileNotFoundError(f"{file_path} is not a file")

    display_name = name or file_path.name
    kind = media_kind(display_name, media_type)
    try:
        size = file_path.stat().st_size
    except OSError:
        size = 0

    document = MediaDocument(
        path=str(file_path),
        name=display_name,
        kind=kind,
        media_type=media_type,
        size=size,
    )

    if size == 0:
        document.note = "the file is empty."
        return document

    # The old binary formats are named by their extension and cannot be
    # read by the libraries this project uses.  Saying so plainly is
    # better than letting a reader produce nonsense.
    suffix = file_path.suffix.lower()
    if suffix == ".xls":
        document.note = (
            "This is an old-style .xls file.  It needs a spreadsheet reader "
            "for that format, which is not installed here, so I could not "
            "read it -- send it as .xlsx or .csv and I will read it."
        )
        return document
    if suffix == ".doc":
        document.note = (
            "This is an old-style .doc file.  It needs a document reader for "
            "that format, which is not installed here, so I could not read "
            "it -- send it as .docx or .pdf and I will read it."
        )
        return document

    if kind in ("audio", "video"):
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

    if kind == "unknown":
        # Not a kind we know: try it as plain text rather than refusing
        # outright.  A file with an unknown name is often a file with an
        # unhelpfully named extension, and text is the safest guess.
        try:
            document.text = _read_text_file(file_path)
        except OSError as error:
            document.note = f"I could not read the file: {error}"
            return document
        document.note = "I read it as plain text because I do not know that file type."
    elif kind == "text":
        try:
            document.text = _read_text_file(file_path)
        except OSError as error:
            document.note = f"I could not read the file: {error}"
            return document
    else:
        from ..corpus.loaders import load_document

        try:
            loaded = load_document(file_path, title=display_name)
        except Exception as error:  # noqa: BLE001 - any reader may fail in its own way
            document.note = f"I could not read the file: {error}"
            return document
        document.text = loaded.text or ""
        document.pages = int(getattr(loaded, "page_count", 0) or 0)
        if not document.text.strip():
            document.note = (
                "I read the file but found no text in it -- it may be a "
                "scan without a text layer, or a picture of a page."
            )

    if len(document.text) > max_chars:
        document.text = document.text[:max_chars]
        document.truncated = True
    return document


def read_media_dir(
    directory: str | os.PathLike[str],
    *,
    max_chars: int = DEFAULT_MAX_CHARS,
    types: dict[str, str] | None = None,
) -> list[MediaDocument]:
    """Read every file in a directory, the ones that can be read first.

    A file that cannot be read is still listed -- with its note -- so
    that the student can see that it arrived even though it could not be
    opened.
    """

    folder = Path(directory)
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
    return found


def describe(document: MediaDocument) -> str:
    """One sentence about a file, for the chat.

    The student is deciding whether to ask about the file, so the
    sentence has to say two things at once: what it is, and whether it
    could be read.  "A PDF I could not read" is the honest answer when
    the reader failed, and it is much better than silence.
    """

    size = ""
    if document.size:
        if document.size >= 1024 * 1024:
            size = f", {document.size / (1024 * 1024):.1f} MB"
        else:
            size = f", {max(1, document.size // 1024)} KB"
    kinds = {
        "pdf": "A PDF",
        "image": "A picture",
        "spreadsheet": "A spreadsheet",
        "document": "A document",
        "text": "A text file",
        "audio": "A voice note",
        "video": "A video",
    }
    what = kinds.get(document.kind, "A file")
    head = f'{what} called "{document.name}"{size}'
    if document.note:
        return f"{head} -- {document.note}"
    if document.pages:
        return f"{head} -- I read {document.pages} page{'s' if document.pages != 1 else ''} of it."
    return f"{head} -- I read it."


def media_file_name(name: str, *, media_type: str = "") -> str:
    """A safe file name for something that arrived from a group chat.

    Group chat file names can hold anything at all -- a path, a drive
    letter, a name with a colon in it.  A file name that is built from
    the outside has to be safe to join onto a directory, so the odd
    characters go and the extension is kept, because the extension is
    what says what the file is.
    """

    import re

    raw = str(name or "").strip()
    suffix = Path(raw).suffix.lower()
    stem = Path(raw).stem if suffix else raw
    stem = re.sub(r"[^A-Za-z0-9._-]+", "_", stem).strip("._-") or "file"
    stem = stem[:80]
    known = _PDF | _IMAGE | _SHEET | _DOCUMENT | _TEXT | _AUDIO | _VIDEO
    if suffix not in known:
        mime = str(media_type or "").split(";")[0].strip().lower()
        suffix = _MIME_EXTENSIONS.get(mime, "")
    return f"{stem}{suffix}"


__all__ = [
    "DEFAULT_MAX_CHARS",
    "MediaDocument",
    "describe",
    "media_file_name",
    "media_kind",
    "read_media",
    "read_media_dir",
]
