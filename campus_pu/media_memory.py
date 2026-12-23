"""The files that arrive on WhatsApp, read and remembered.

A lot of what a university tells a student arrives as a file rather than
as a message: the exam notice is a PDF, the marks sheet is a
spreadsheet, the noticeboard is a photograph of a printed notice.  The
bridge keeps those files in a folder; this reads them and makes them
part of what the assistant knows.

**Reading is the corpus's own reading.**  The PDF reader, the
spreadsheet reader and the OCR are the ones the corpus already uses, so
a file that arrives on a phone and a file that is uploaded through the
browser come out the same way, with the same page breaks, the same
tables turned into rows and the same OCR.  A picture of a notice is
read by OCR, because that is what a notice in a photograph is.

**Saving is the corpus's own saving.**  The text becomes a document in
the student's own material, with the file's own name as its title and
its provenance written down.  So the assistant can answer from it
later, can cite it by name, and the student can take it away again
like anything else they supplied.

**A file that cannot be read is not forgotten.**  The reason is kept
and shown -- "this is a scan and the OCR could not be installed" is a
very different thing from "this file is empty" -- and the file is
tried again on the next pass, because the reason may be fixed.
"""

from __future__ import annotations

import re
import time
from pathlib import Path
from typing import Any

from .integrations import media as media_api

#: The prefix of the documents that arrive on a phone.  It keeps them
#: apart from the documents the student typed, and it makes them easy
#: to find -- and to remove -- later.
DOCUMENT_PREFIX = "whatsapp-media-"

#: How much of a file's text is kept in the account's own record.  The
#: whole text is in the corpus; the record keeps enough to answer a
#: question about the file before the index has been rebuilt.
RECORD_EXCERPT = 40000


def document_name(name: str) -> str:
    """The name of the corpus document for a file that arrived.

    **The file's own name goes into the document name, extension and
    all.**  The name used to be the file's *stem* only, and that made
    every file whose stem collided share one document: the group sent
    ``BSS.Bkash`` and ``BSS.Steadfast``, and both asked for
    ``whatsapp-media-BSS.md``.  Each pass then found the other file
    missing from the document's metadata, read it again, saved it over
    the first one, and rebuilt the whole index -- and the next pass
    did the same, forever.  The student's chat sat under that rebuild
    and answered in forty seconds instead of two.  The whole name
    (sanitised) keeps one document per file, whatever the group
    names its files.
    """

    import re

    safe = re.sub(r"[^A-Za-z0-9._-]+", "_", str(name or "").strip())
    safe = safe.strip("._-") or "file"
    return f"{DOCUMENT_PREFIX}{safe[:90]}.md"


def _meta_path(path: Path) -> Path:
    return path.with_suffix(path.suffix + ".meta.json")


def remembered_text(settings: Any, name: str) -> str:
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
    paragraphs = body.split("\n\n")
    if len(paragraphs) < 3:
        return ""
    return "\n\n".join(paragraphs[2:]).strip()[:RECORD_EXCERPT]


def already_remembered(settings: Any, name: str, size: int) -> bool:
    """Whether this file has already been read and saved.

    The size is part of the answer: a group sends the same notice
    again with new contents, and a file whose size changed is a file
    whose contents changed, so it is read again.
    """

    try:
        from .knowledge import manual_dir

        path = manual_dir(settings) / "documents" / document_name(name)
        meta = _meta_path(path)
        if not path.exists() or not meta.exists():
            return False
        import json

        payload = json.loads(meta.read_text(encoding="utf-8"))
        # **The name is remembered too.**  Two files of one size and the
        # old check read "remembered" for the wrong file -- so a group
        # that sent two sheets of the same byte count had the second
        # one silently treated as the first.
        if str(payload.get("source_file") or "") != str(name):
            return False
        return int(payload.get("source_size") or 0) == int(size or 0)
    except Exception:  # noqa: BLE001 - a file that cannot be checked is not remembered
        return False


#: A value written beside a word that says it is a secret, or a key in a
#: shape that is recognisably one.  A file that arrives in a group is not
#: chosen by the student, so what it holds must not become quotable.
_SECRET_RE = re.compile(
    r"""(?ix)
    ((?:password|passwd|pwd|secret|api[_-]?key|access[_-]?token|private[_-]?key)
     ["']?\s*[:=]\s*)
    (?:(["'])(.*?)\2|([^\s"';,}<]{4,}))
    """, re.DOTALL
)
_KEY_RE = re.compile(r"\b(?:AIza[0-9A-Za-z_-]{30,}|AQ\.[0-9A-Za-z_-]{30,}|sk-[0-9A-Za-z_-]{20,})")


def without_secrets(text: str) -> str:
    """``text`` with passwords and keys blanked out."""

    scrubbed = _SECRET_RE.sub(
        lambda match: match.group(1) + "[hidden]", text or ""
    )
    return _KEY_RE.sub("[hidden]", scrubbed)


def save_as_memory(
    settings: Any,
    document: media_api.MediaDocument,
    *,
    source: str = "the student's linked phone",
) -> bool:
    """Save one file's text into the corpus, as the student's material.

    True when the corpus changed.  The index is rebuilt afterwards, so
    the assistant learns the file without being asked to.
    """

    if settings is None:
        return False
    text = without_secrets(document.text).strip()
    if not text:
        return False
    try:
        from .knowledge import manual_dir
        from .util import write_json

        directory = manual_dir(settings) / "documents"
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / document_name(document.name)
        lines = [
            f"# {document.name}",
            "",
            f"This is the file **{document.name}** that arrived on "
            f"{source}.  It was read"
            + (f" ({document.pages} page{'s' if document.pages != 1 else ''})" if document.pages else "")
            + " and this is what it says.",
            "",
            text,
            "",
            "**Provenance:** Supplied by the student from "
            f"{source}.  This is the student's own material, not the "
            "university's official documents.",
            "",
        ]
        body = "\n".join(lines)
        previous = path.read_text(encoding="utf-8") if path.exists() else ""
        if previous == body:
            return False
        path.write_text(body, encoding="utf-8")
        write_json(
            _meta_path(path),
            {
                "title": document.name,
                "authority": "supplied",
                "url": source,
                "publisher": "Supplied by the student",
                "notes": (
                    f"A file that arrived on {source}, read by the assistant. "
                    "It is the student's own material."
                ),
                "retrieved_at": time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime()),
                "kind": "document",
                "source_file": document.name,
                "source_size": int(document.size or 0),
                "source_kind": document.kind,
            },
        )
    except Exception:  # noqa: BLE001 - the file is still on disk and is tried again
        return False
    return True


def remember_arrived(
    settings: Any,
    directory: str | Path,
    *,
    source: str = "the student's linked phone",
    types: dict[str, str] | None = None,
) -> list[dict[str, Any]]:
    """Read every file that arrived and save it as memory.

    The list that comes back says what happened to each file, so the
    student can be told about the ones that could not be read and the
    ones that can be asked about.
    """

    folder = Path(directory)
    if settings is None or not folder.is_dir():
        return []
    results: list[dict[str, Any]] = []
    changed = False
    for entry in sorted(folder.iterdir()):
        if not entry.is_file():
            continue
        try:
            size = entry.stat().st_size
        except OSError:
            size = 0
        if already_remembered(settings, entry.name, size):
            # The file was read on an earlier pass, so it is not read
            # again.  It is still a file that arrived, and it is put
            # back into the record by :func:`remembered_files`.
            continue
        # The type the file arrived as, when its name does not say it.
        hint = str((types or {}).get(entry.name, "") or "")
        try:
            document = media_api.read_media(entry, media_type=hint)
        except Exception as error:  # noqa: BLE001 - one bad file must not stop the rest
            results.append(
                {
                    "name": entry.name,
                    "kind": media_api.media_kind(entry.name, hint),
                    "size": size,
                    "read": False,
                    "note": f"I could not read the file: {error}",
                    "text": "",
                }
            )
            continue
        saved = save_as_memory(settings, document, source=source)
        changed = changed or saved
        results.append(
            {
                "name": document.name,
                "kind": document.kind,
                "size": document.size,
                "read": bool(document.text.strip()),
                "saved": saved,
                "note": document.note,
                "pages": document.pages,
                "text": without_secrets(document.text)[:RECORD_EXCERPT],
            }
        )
    if changed:
        try:
            from .knowledge import schedule_reindex

            schedule_reindex(settings)
        except Exception:  # noqa: BLE001 - the documents are written either way
            pass
    return results


def remembered_files(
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


def summarise(results: list[dict[str, Any]]) -> str:
    """A sentence about the files that arrived, for the chat and the record."""

    if not results:
        return ""
    read = [item for item in results if item.get("read")]
    unread = [item for item in results if not item.get("read")]
    parts: list[str] = []
    if read:
        names = ", ".join(f'"{item["name"]}"' for item in read[:6])
        more = "" if len(read) <= 6 else f" and {len(read) - 6} more"
        parts.append(f"I read {len(read)} file(s): {names}{more}.")
    if unread:
        names = ", ".join(f'"{item["name"]}"' for item in unread[:6])
        parts.append(
            f"I could not read {len(unread)} file(s): {names}."
        )
    return " ".join(parts)


__all__ = [
    "DOCUMENT_PREFIX",
    "RECORD_EXCERPT",
    "already_remembered",
    "document_name",
    "remember_arrived",
    "remembered_files",
    "remembered_text",
    "save_as_memory",
    "summarise",
]
