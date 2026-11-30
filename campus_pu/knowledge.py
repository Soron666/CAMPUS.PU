"""The part of CAMPUS.PU the student can teach.

CAMPUS.PU has no weights to train.  Its knowledge lives in a corpus of
documents, and the corpus is *read* when a question is asked, not
memorised into a model.  So the honest answer to "how do I train it" is:

    **You do not train the model.  You give it documents.**

That is not a consolation prize.  It is the whole point of the design.
A document added to the corpus can be cited, quoted, dated and removed
again; a fact memorised into a model's weights can do none of those
things, and it is the difference between a system that can be shown to
be right and one that has to be believed.  The proposal's §3 says it
plainly: Reading B (retrieval), not Reading A (memorisation), because
the knowledge has to be citable, updatable and evaluable.

This module is the door into that corpus.

Three kinds of material live here, and they are kept apart on purpose
because they carry different weight:

``documents/``
    Material the student supplies -- a lecture note, a prospectus, a
    screenshot of a notice, a photograph of a handbook page.

``corrections/``
    Answers the student found to be wrong, with the right answer and
    where they got it.  This is the self-learning loop: the assistant
    gets something wrong, the student says so, and the correction
    becomes a document the assistant can read and cite next time.

``questions/``
    Hand-written question/answer pairs -- the "manual data" in the
    sense the question was asked.

Every one of them is written with its provenance, and **the authority
is never "official" unless it really is**.  A document downloaded from
the university is official.  A note a student typed at midnight is not,
and a system that labels it "official" has thrown away the one property
that makes its citations worth reading.  The authority is carried
through to the citation and shown in the interface, so a student can
always see whether an answer came from the university or from them.
"""

from __future__ import annotations

import json
import re
import shutil
import threading
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from .util import now_iso, slugify, stable_hash, write_json
from .corpus import models as corpus_models

#: The formats the corpus can actually read.  Kept in step with the
#: loaders so that a document the assistant cannot index is refused at the
#: door rather than accepted and forgotten.
SUPPORTED_SUFFIXES = {".pdf", ".txt", ".md", ".markdown", ".html", ".htm", ".docx", ".csv"}

#: The office formats that are read with a library rather than with the
#: standard library: a spreadsheet is a zip of XML too, but the one that
#: says what is in which cell, and ``openpyxl`` is already installed.
XLSX_SUFFIXES = {".xlsx", ".xlsm"}

#: Pictures.  They are kept for the record and *read* -- by a model that
#: can see -- so that a photograph of a notice becomes a document the
#: assistant can cite.
IMAGE_SUFFIXES = {
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".tif", ".tiff",
}

SUPPORTED_SUFFIXES |= XLSX_SUFFIXES | IMAGE_SUFFIXES

#: The directory, under the corpus, that holds everything the student
#: supplied.
MANUAL_DIRNAME = "manual"

#: The authority recorded for material that came from the student.
AUTHORITY_SUPPLIED = "supplied"
AUTHORITY_CORRECTION = "student correction"

#: The authorities that mean "this came from the university".
OFFICIAL_AUTHORITIES = corpus_models.OFFICIAL_AUTHORITIES


@dataclass
class KnowledgeItem:
    """One thing the student has taught the assistant."""

    kind: str            # document | correction | question
    title: str
    path: Path
    authority: str = AUTHORITY_SUPPLIED
    source: str = ""     # where it came from, in the student's words
    supplied_by: str = ""
    supplied_at: str = ""
    notes: str = ""
    size: int = 0

    @property
    def is_official(self) -> bool:
        return self.authority.lower() in OFFICIAL_AUTHORITIES

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "title": self.title,
            "path": str(self.path),
            "authority": self.authority,
            "source": self.source,
            "supplied_by": self.supplied_by,
            "supplied_at": self.supplied_at,
            "notes": self.notes,
            "size": self.size,
            "official": self.is_official,
        }


def manual_dir(settings: Any) -> Path:
    """The directory holding everything the student supplied."""

    return Path(settings.corpus_dir) / MANUAL_DIRNAME


def _meta_path(document_path: Path) -> Path:
    return document_path.with_suffix(document_path.suffix + ".meta.json")


def _write_meta(document_path: Path, payload: dict[str, Any]) -> None:
    write_json(_meta_path(document_path), payload)


def _read_meta(document_path: Path) -> dict[str, Any]:
    path = _meta_path(document_path)
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def add_document(
    settings: Any,
    source_path: str | Path,
    *,
    title: str = "",
    source: str = "",
    notes: str = "",
    supplied_by: str = "",
    kind: str = "document",
) -> KnowledgeItem:
    """Copy a file into the manual corpus and record where it came from.

    The file is copied rather than referenced, so the corpus stays
    self-contained: a zip of the project carries everything the student
    taught it, and a document that was moved or deleted cannot take the
    knowledge with it.

    A picture is the one file that is not copied in on its own.  A
    picture has no text in it, so what is indexed is *what was read out
    of it*: the picture is kept for the record and a document carrying
    that reading sits beside it, and it is the document the assistant
    cites.
    """

    origin = Path(source_path)
    if not origin.exists():
        raise FileNotFoundError(f"{origin} does not exist")
    if not origin.is_file():
        raise ValueError(f"{origin} is not a file")

    # A file the index cannot read must be refused here, not accepted and
    # then quietly ignored: a document that was copied in but never
    # indexed is a document the assistant will never cite, and the student
    # has no way of telling that apart from a document that was ignored.
    suffix = origin.suffix.lower()
    if suffix not in SUPPORTED_SUFFIXES:
        supported = ", ".join(sorted(SUPPORTED_SUFFIXES))
        if suffix == ".xls":
            # The old binary Excel format is a different format entirely
            # and needs a different library, which is not installed.  It
            # is named here rather than refused in a general way, because
            # "save it as .xlsx" is the whole answer and a student who
            # does not get it will just try the upload again.
            raise ValueError(
                f"{origin.name} is an old-style Excel (.xls) file. CAMPUS.PU "
                "reads .xlsx, which is what Excel calls 'Excel Workbook' "
                "when it saves -- open the file, choose Save As, pick "
                "Excel Workbook (.xlsx), and add it again."
            )
        raise ValueError(
            f"{origin.name} is a {suffix or 'file with no extension'} file. "
            f"CAMPUS.PU reads: {supported}. "
            "Save it as one of those (a Word file can be saved as .txt, and "
            "a table as .csv) and add it again."
        )

    target_dir = manual_dir(settings) / "documents"
    target_dir.mkdir(parents=True, exist_ok=True)

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    stem = slugify(title or origin.stem) or "document"
    target = target_dir / f"{stamp}-{stem}{suffix}"

    shutil.copy2(origin, target)

    if suffix in IMAGE_SUFFIXES:
        # The picture stays for the record; the reading of it is what
        # gets indexed, so the assistant has something to cite.
        item = _add_image_reading(settings, target, item_title=title or origin.stem)
        item.source = source
        item.supplied_by = supplied_by or _default_author()
        # The notes the student gave are *added to* the note that says
        # where this document came from, not written over it: the fact
        # that this is a model's reading of a picture, and which model,
        # is the part that must not be lost.
        if notes:
            item.notes = f"{item.notes} {notes}".strip()
        # The kind is *not* the caller's default here.  A picture is
        # indexed as a picture, and the reading beside it is what the
        # assistant cites; calling it a plain document would hide the
        # one thing a reader of the list needs to know about it.
        item.supplied_at = now_iso()
        _write_meta(
            item.path,
            {
                "title": item.title,
                "authority": item.authority,
                "url": source or None,
                "publisher": "Supplied by " + item.supplied_by,
                "notes": item.notes,
                "retrieved_at": item.supplied_at,
                "supplied_by": item.supplied_by,
                "supplied_at": item.supplied_at,
                "kind": item.kind,
                "original_file": target.name,
            },
        )
        return item

    item = KnowledgeItem(
        kind=kind,
        title=title or origin.stem.replace("_", " ").replace("-", " "),
        path=target,
        authority=AUTHORITY_SUPPLIED,
        source=source,
        supplied_by=supplied_by or _default_author(),
        supplied_at=now_iso(),
        notes=notes,
        size=target.stat().st_size,
    )

    _write_meta(
        target,
        {
            "title": item.title,
            "authority": item.authority,
            "url": source or None,
            "publisher": "Supplied by " + item.supplied_by,
            "notes": item.notes,
            "retrieved_at": item.supplied_at,
            "supplied_by": item.supplied_by,
            "supplied_at": item.supplied_at,
            "kind": item.kind,
        },
    )
    return item


def add_upload(
    settings: Any,
    source_path: str | Path,
    *,
    filename: str = "",
    title: str = "",
    source: str = "",
    notes: str = "",
    supplied_by: str = "",
) -> KnowledgeItem:
    """Add a file the student uploaded through the browser.

    This is the same door as :func:`add_document`, with the two things
    an upload needs and a command line does not: the name the browser
    gave the file, which may not match the name on disk, and a rebuild
    of the index afterwards, because nobody is going to run a command
    to make the new document findable.

    The picture case is worth spelling out.  A picture has no text in
    it, so what gets indexed is *what was read out of it*: the picture
    is kept for the record and a document carrying that reading sits
    beside it, and it is the document the assistant cites.  Reading the
    picture needs a model that can see, and it takes a while -- the
    interface says so while it happens rather than appearing to hang.
    """

    origin = Path(source_path)
    if not origin.exists():
        raise FileNotFoundError("the uploaded file did not arrive")

    # The browser's filename is checked before anything is copied, so a
    # refused upload leaves nothing behind.
    shown = filename or origin.name
    suffix = Path(shown).suffix.lower() or origin.suffix.lower()
    if suffix not in SUPPORTED_SUFFIXES:
        if suffix == ".xls":
            raise ValueError(
                f"'{shown}' is an old-style Excel (.xls) file. CAMPUS.PU "
                "reads .xlsx -- open the file, choose Save As, pick Excel "
                "Workbook (.xlsx), and add it again."
            )
        supported = ", ".join(sorted(SUPPORTED_SUFFIXES))
        raise ValueError(
            f"'{shown}' is a {suffix or 'file with no extension'} file. "
            f"CAMPUS.PU reads: {supported}."
        )

    if suffix == ".pdf" and not _pdf_has_text(origin):
        # A scanned PDF is a stack of pictures: there is no text in it
        # for the index to read.  It used to be copied in, reported as
        # "Saved", and then silently dropped by the rebuild -- the
        # assistant never knew the document existed.  Now its pages are
        # read like pictures; if nothing can read them, it is refused
        # and the student is told why.
        item = _add_scanned_pdf(
            settings,
            origin,
            shown=shown,
            title=title or Path(shown).stem.replace("_", " ").replace("-", " "),
            source=source,
            notes=notes,
            supplied_by=supplied_by,
        )
        _schedule_reindex(settings)
        return item

    item = add_document(
        settings,
        origin,
        title=title or Path(shown).stem.replace("_", " ").replace("-", " "),
        source=source,
        notes=notes,
        supplied_by=supplied_by,
    )
    _schedule_reindex(settings)
    return item


#: The most pages of a scanned PDF that are read as pictures.  Each page
#: is one request to a model that can see.
MAX_SCANNED_PAGES = 20


def _pdf_has_text(path: Path) -> bool:
    """Does this PDF carry text the index can read?"""

    from .corpus.loaders import _load_pdf_text

    try:
        return any(page.strip() for page in _load_pdf_text(path))
    except Exception:  # noqa: BLE001 - treated as "no text"
        return False


def _add_scanned_pdf(
    settings: Any,
    origin: Path,
    *,
    shown: str,
    title: str,
    source: str,
    notes: str,
    supplied_by: str,
) -> KnowledgeItem:
    """Read a text-less PDF page by page, as pictures."""

    from . import vision

    try:
        import pypdfium2  # type: ignore
    except Exception as error:  # noqa: BLE001
        raise ValueError(
            f"'{shown}' is a scanned PDF (it has no text in it) and it "
            f"cannot be opened to read its pages ({error})."
        ) from error

    import tempfile

    sections: list[str] = []
    models: set[str] = set()
    last_note = ""
    with tempfile.TemporaryDirectory() as scratch:
        document = pypdfium2.PdfDocument(str(origin))
        try:
            total = len(document)
            for index in range(min(total, MAX_SCANNED_PAGES)):
                image_path = Path(scratch) / f"page-{index + 1}.png"
                document[index].render(scale=2.0).to_pil().save(image_path)
                reading = vision.read_image(image_path)
                if reading.read and reading.text:
                    sections.append(f"Page {index + 1}\n{reading.text}")
                    models.add(reading.model)
                else:
                    last_note = reading.note or last_note
        finally:
            document.close()

    if not sections:
        raise ValueError(
            f"'{shown}' is a scanned PDF: it holds pictures of pages, not "
            "text, so there is nothing to index. "
            + (last_note + " " if last_note else "")
            + "Either save a text version of it (PDF made from Word, or "
            ".txt) or give the assistant a model that can read pictures "
            "(a Gemini API key)."
        )

    target_dir = manual_dir(settings) / "documents"
    target_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    stem = slugify(title or origin.stem) or "document"
    pdf_copy = target_dir / f"{stamp}-{stem}.pdf"
    shutil.copy2(origin, pdf_copy)
    target = pdf_copy.with_suffix(".md")
    reader = ", ".join(sorted(models))
    body = "\n\n".join(
        [f"The text read from the scanned PDF {shown} (read by {reader})."] + sections
    )
    target.write_text(body, encoding="utf-8")

    author = supplied_by or _default_author()
    item = KnowledgeItem(
        kind="document",
        title=title,
        path=target,
        authority=AUTHORITY_SUPPLIED,
        source=source,
        supplied_by=author,
        supplied_at=now_iso(),
        notes=(f"Read from the scanned PDF {shown} by {reader}. " + notes).strip(),
        size=target.stat().st_size,
    )
    _write_meta(
        target,
        {
            "title": item.title,
            "authority": item.authority,
            "url": source or None,
            "publisher": "Supplied by " + author,
            "notes": item.notes,
            "retrieved_at": item.supplied_at,
            "supplied_by": author,
            "supplied_at": item.supplied_at,
            "kind": item.kind,
            "original_file": pdf_copy.name,
        },
    )
    return item


def _add_image_reading(settings: Any, picture: Path, *, item_title: str) -> KnowledgeItem:
    """Read a picture and write down what was read out of it.

    What is written is the reading, and it says so: the document opens
    with the file it came from and the model that read it, so a citation
    to it says "read from the picture you supplied" rather than pretending
    the university published it.
    """

    from . import vision

    reading = vision.read_image(picture)

    lines = [
        f"The text read from the picture {picture.name}.",
        "",
        reading.text if reading.text else reading.description,
        "",
    ]
    if reading.read:
        lines.append(f"(Read by {reading.model}.)")
    elif reading.note:
        lines.append(f"({reading.note})")

    target = picture.with_suffix(".md")
    target.write_text("\n".join(lines), encoding="utf-8")

    return KnowledgeItem(
        kind="image",
        title=item_title.replace("_", " ").replace("-", " "),
        path=target,
        authority=AUTHORITY_SUPPLIED,
        source="",
        supplied_by="",
        supplied_at=now_iso(),
        notes=(
            f"Read from the picture {picture.name}."
            if reading.read
            else f"The picture {picture.name} could not be read. {reading.note}"
        ),
        size=target.stat().st_size,
    )


def add_correction(
    settings: Any,
    *,
    question: str,
    correct_answer: str,
    source: str = "",
    wrong_answer: str = "",
    notes: str = "",
    supplied_by: str = "",
) -> KnowledgeItem:
    """Record that an answer was wrong, and what the right answer is.

    This is the self-learning loop.  The correction is written as a
    document with a heading per field, because the chunker keys
    sections on headings and a citation that can say *what was wrong and
    what is right* is worth far more than a paragraph of prose.

    The document is written as one section with the answer first, and
    that order is deliberate.  The answerer quotes the sentence in the
    passage that best matches the question, and a sentence that restates
    the question matches it perfectly -- so if the question came first,
    the assistant would quote the student's own question back at them
    instead of the answer.  The question still goes in the document,
    because the retriever needs it there to find the correction at all;
    it simply does not come first.
    """

    question = (question or "").strip()
    correct_answer = (correct_answer or "").strip()
    if not question:
        raise ValueError("a correction needs the question it corrects")
    if not correct_answer:
        raise ValueError("a correction needs the right answer")

    target_dir = manual_dir(settings) / "corrections"
    target_dir.mkdir(parents=True, exist_ok=True)

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    slug = slugify(question)[:60] or "correction"
    target = target_dir / f"{stamp}-{slug}.md"

    lines = [
        "# The correct answer",
        "",
        correct_answer,
        "",
        f"**The question this corrects:** {question}",
        "",
    ]
    if wrong_answer:
        lines += [f"**What was said instead:** {wrong_answer}", ""]
    if source:
        lines += [f"**Where the correct answer comes from:** {source}", ""]
    if notes:
        lines += [f"**Notes:** {notes}", ""]
    lines += [
        "**Provenance:** "
        f"Recorded by {supplied_by or _default_author()} on {now_iso()}. "
        "This is a correction supplied by a student, not an official document.",
        "",
    ]

    target.write_text("\n".join(lines), encoding="utf-8")

    item = KnowledgeItem(
        kind="correction",
        title=f"Correction: {question[:70]}",
        path=target,
        authority=AUTHORITY_CORRECTION,
        source=source,
        supplied_by=supplied_by or _default_author(),
        supplied_at=now_iso(),
        notes=notes,
        size=target.stat().st_size,
    )

    _write_meta(
        target,
        {
            "title": item.title,
            "authority": item.authority,
            "url": source or None,
            "publisher": "Correction by " + item.supplied_by,
            "notes": notes,
            "retrieved_at": item.supplied_at,
            "supplied_by": item.supplied_by,
            "supplied_at": item.supplied_at,
            "kind": "correction",
            "question": question,
            "wrong_answer": wrong_answer,
            "correct_answer": correct_answer,
        },
    )
    return item


def add_text_document(
    settings: Any,
    text: str,
    *,
    title: str = "",
    source: str = "",
    notes: str = "",
    supplied_by: str = "",
) -> KnowledgeItem:
    """Record material the student typed or pasted into the browser.

    Copying a file into the corpus needs a file, and a student with a
    note on their phone does not have one.  The text is written as a
    markdown document, under the same rules as a copied file: it lives
    in the corpus, it is citable, and it is labelled as the student's
    material rather than as an official university document.

    The index is rebuilt in the background afterwards.  That step was
    missing, and the effect was a door that opened onto nothing: the
    material was saved, the interface said "the index is being rebuilt
    now", and the next question was told the corpus did not know,
    because nothing had been rebuilt.  The rebuild now takes seconds
    rather than minutes, so the student can ask straight away.
    """

    body = (text or "").strip()
    if not body:
        raise ValueError("there is nothing to save -- the text is empty")
    if len(body) < 20:
        raise ValueError(
            "that is too short to be worth saving -- write at least a "
            "sentence, so the assistant can tell what it is about"
        )

    target_dir = manual_dir(settings) / "documents"
    target_dir.mkdir(parents=True, exist_ok=True)

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    stem = slugify(title or "note") or "note"
    target = target_dir / f"{stamp}-{stem}.md"

    heading = title.strip() or "Supplied note"
    lines = [f"# {heading}", "", body, ""]
    if source.strip():
        lines += [f"**Where this came from:** {source.strip()}", ""]
    if notes.strip():
        lines += [f"**Notes:** {notes.strip()}", ""]
    lines += [
        f"**Provenance:** Supplied by {supplied_by or _default_author()} "
        f"on {now_iso()}. This is material the student supplied, not an "
        "official document.",
        "",
    ]
    target.write_text("\n".join(lines), encoding="utf-8")

    item = KnowledgeItem(
        kind="document",
        title=heading,
        path=target,
        authority=AUTHORITY_SUPPLIED,
        source=source,
        supplied_by=supplied_by or _default_author(),
        supplied_at=now_iso(),
        notes=notes,
        size=target.stat().st_size,
    )

    _write_meta(
        target,
        {
            "title": item.title,
            "authority": item.authority,
            "url": source or None,
            "publisher": "Supplied by " + item.supplied_by,
            "notes": notes,
            "retrieved_at": item.supplied_at,
            "supplied_by": item.supplied_by,
            "supplied_at": item.supplied_at,
            "kind": "document",
        },
    )
    _schedule_reindex(settings)
    return item


def add_question_pair(
    settings: Any,
    *,
    question: str,
    answer: str,
    source: str = "",
    notes: str = "",
    supplied_by: str = "",
) -> KnowledgeItem:
    """Record a hand-written question and its answer."""

    question = (question or "").strip()
    answer = (answer or "").strip()
    if not question or not answer:
        raise ValueError("a question pair needs both a question and an answer")

    target_dir = manual_dir(settings) / "questions"
    target_dir.mkdir(parents=True, exist_ok=True)

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    slug = slugify(question)[:60] or "question"
    target = target_dir / f"{stamp}-{slug}.md"

    lines = [
        "# The answer",
        "",
        answer,
        "",
        f"**The question:** {question}",
        "",
    ]
    if source:
        lines += [f"**Source:** {source}", ""]
    if notes:
        lines += [f"**Notes:** {notes}", ""]
    lines += [
        f"**Provenance:** Supplied by {supplied_by or _default_author()} on {now_iso()}.",
        "",
    ]

    target.write_text("\n".join(lines), encoding="utf-8")

    item = KnowledgeItem(
        kind="question",
        title=question[:90],
        path=target,
        authority=AUTHORITY_SUPPLIED,
        source=source,
        supplied_by=supplied_by or _default_author(),
        supplied_at=now_iso(),
        notes=notes,
        size=target.stat().st_size,
    )

    _write_meta(
        target,
        {
            "title": item.title,
            "authority": item.authority,
            "url": source or None,
            "publisher": "Supplied by " + item.supplied_by,
            "notes": notes,
            "retrieved_at": item.supplied_at,
            "supplied_by": item.supplied_by,
            "supplied_at": item.supplied_at,
            "kind": "question",
        },
    )
    return item


def list_knowledge(settings: Any) -> list[KnowledgeItem]:
    """Everything the student has supplied, newest first."""

    root = manual_dir(settings)
    if not root.exists():
        return []

    items: list[KnowledgeItem] = []
    for kind, folder in (
        ("document", "documents"),
        ("correction", "corrections"),
        ("question", "questions"),
    ):
        directory = root / folder
        if not directory.exists():
            continue
        for path in sorted(directory.glob("*")):
            if not path.is_file() or path.name.endswith(".meta.json"):
                continue
            # A picture is kept for the record, but the thing that is
            # actually indexed -- and therefore the thing the assistant
            # cites -- is the reading written beside it.  Listing the
            # picture as well would show the student two entries for one
            # document, one of which the assistant can never reach.
            if path.suffix.lower() in IMAGE_SUFFIXES:
                continue
            # The same goes for a scanned PDF: the reading beside it is
            # the document, the PDF is only kept for the record.
            if path.suffix.lower() == ".pdf":
                reading = path.with_suffix(".md")
                if reading.exists() and _read_meta(reading).get("original_file") == path.name:
                    continue
            meta = _read_meta(path)
            items.append(
                KnowledgeItem(
                    kind=meta.get("kind") or kind,
                    title=meta.get("title") or path.stem,
                    path=path,
                    authority=meta.get("authority", AUTHORITY_SUPPLIED),
                    source=meta.get("url") or "",
                    supplied_by=meta.get("supplied_by", ""),
                    supplied_at=meta.get("supplied_at", ""),
                    notes=meta.get("notes", ""),
                    size=path.stat().st_size,
                )
            )

    items.sort(key=lambda item: item.supplied_at or "", reverse=True)
    return items


def knowledge_summary(settings: Any) -> dict[str, Any]:
    """A summary for the interface."""

    items = list_knowledge(settings)
    by_kind: dict[str, int] = {}
    for item in items:
        by_kind[item.kind] = by_kind.get(item.kind, 0) + 1
    return {
        "count": len(items),
        "by_kind": by_kind,
        "items": [item.to_dict() for item in items],
    }


def _default_author() -> str:
    """Who to credit when nobody says."""

    from .config import Settings

    try:
        return Settings.from_env().user_name or "the student"
    except Exception:
        return "the student"


def correction_from_answer(
    settings: Any,
    *,
    question: str,
    wrong_answer: str,
    correct_answer: str,
    source: str = "",
    supplied_by: str = "",
) -> KnowledgeItem:
    """Record a correction and make it retrievable straight away.

    Saving the file is only half of it: the correction has to be in the
    index before the next question can reach it.  The re-index runs in
    the background because it takes a few seconds and the student
    should not be made to wait for it.
    """

    item = add_correction(
        settings,
        question=question,
        correct_answer=correct_answer,
        source=source,
        wrong_answer=wrong_answer,
        supplied_by=supplied_by,
    )
    _schedule_reindex(settings)
    return item


_REINDEX_STATE: dict[str, Any] = {
    "running": False,
    "pending": False,
    "finished_at": "",
    "error": "",
}
_STATE_LOCK = threading.Lock()

#: Callbacks run after a background re-index finishes.  The service keeps
#: the loaded index in memory, so it has to be told to drop it and read
#: the new one -- otherwise a correction is saved and then ignored.
_REINDEX_CALLBACKS: list[Any] = []

#: Only one build may run at a time.  Two builds writing the same index
#: files at once can interleave and leave a half-written index behind,
#: and it is easy to ask for two: the command line rebuilds after it has
#: saved a correction, while the service rebuilds in the background.
_BUILD_LOCK = threading.Lock()


def rebuild_index(settings: Any) -> Any:
    """Rebuild the corpus index, one build at a time."""

    with _BUILD_LOCK:
        from .corpus.pipeline import build_corpus

        return build_corpus(settings)


def on_reindex(callback: Any) -> None:
    """Register a callback to run after the next background re-index."""

    _REINDEX_CALLBACKS.append(callback)


def schedule_reindex(settings: Any) -> None:
    """Rebuild the index in the background.

    The public door to the builder below, for the collectors that write
    new documents: a page that changed, a post that is new.  The
    rebuild takes seconds, so it happens in the background and a
    question that arrives meanwhile is answered from the index that is
    already there.
    """

    _schedule_reindex(settings)


def _schedule_reindex(settings: Any) -> None:
    """Rebuild the index in the background.

    The flag is set *before* the thread starts, not inside it.  Two
    calls that arrive together must not both start a build -- two
    builds writing the same index files can interleave and leave a
    half-written index behind -- and a caller that asks "is a rebuild
    running?" must not be told "no" in the window between the call and
    the thread being scheduled.
    """

    with _STATE_LOCK:
        if _REINDEX_STATE["running"]:
            # A build is already running, and it may have started before
            # this document was saved.  Remember to build once more when
            # it finishes -- otherwise the document that arrived during a
            # build is saved, reported as "Saved", and never indexed.
            _REINDEX_STATE["pending"] = True
            return
        _REINDEX_STATE["running"] = True
        _REINDEX_STATE["pending"] = False

    def run() -> None:
        try:
            while True:
                try:
                    rebuild_index(settings)
                    _REINDEX_STATE["finished_at"] = now_iso()
                    _REINDEX_STATE["error"] = ""
                    for callback in list(_REINDEX_CALLBACKS):
                        try:
                            callback()
                        except Exception:  # noqa: BLE001 - a listener must not break the rebuild
                            pass
                except Exception as error:  # noqa: BLE001 - reported, not raised
                    _REINDEX_STATE["error"] = f"{type(error).__name__}: {error}"
                with _STATE_LOCK:
                    if not _REINDEX_STATE["pending"]:
                        _REINDEX_STATE["running"] = False
                        return
                    _REINDEX_STATE["pending"] = False
        except BaseException:  # pragma: no cover - never leave the flag stuck
            with _STATE_LOCK:
                _REINDEX_STATE["running"] = False
            raise

    threading.Thread(target=run, daemon=True).start()


def wait_for_reindex(timeout: float = 120.0) -> bool:
    """Wait until no background rebuild is running.

    This is for the places that need the rebuild to have finished
    before they go on -- a test that reads the index back, and a
    bundle that is being assembled from the corpus.
    """

    import time

    deadline = time.time() + timeout
    while _REINDEX_STATE["running"] and time.time() < deadline:
        time.sleep(0.05)
    return not _REINDEX_STATE["running"]


def index_is_stale(settings: Any) -> bool:
    """Is the index older than the corpus it was built from?

    A document that was collected but never indexed is a document the
    assistant cannot cite.  The refresh rebuilds when a page *changes*,
    but a page collected for the first time -- or an index that was
    simply never rebuilt after a collection -- needs the same rebuild.
    This asks the question directly instead of waiting for the next
    change to come along and announce it.
    """

    from .corpus.pipeline import discover_documents

    manifest_path = Path(settings.index_dir) / "manifest.json"
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return True

    built_at = _timestamp(str(manifest.get("built_at") or ""))
    if not built_at:
        return True

    for path in discover_documents(Path(settings.corpus_dir)):
        try:
            if path.stat().st_mtime > built_at + 1.0:
                return True
        except OSError:
            continue
    return False


def _timestamp(text: str) -> float:
    """The moment an ISO timestamp names, or 0."""

    try:
        return datetime.fromisoformat(text).timestamp()
    except (TypeError, ValueError):
        return 0.0


def reindex_status() -> dict[str, Any]:
    """Whether a background re-index is running."""

    return dict(_REINDEX_STATE)
