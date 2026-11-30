"""Chunking with page-accurate provenance.

Rules
-----
1. A chunk never spans a page boundary in a paginated document.  If it did,
   a citation would have to name a page that only partly supports the
   claim, which is exactly the sloppiness the project is trying to avoid.
2. Paragraphs are never split mid-sentence unless a single paragraph is
   larger than the target size, in which case it is split on sentence
   boundaries.
3. Consecutive chunks overlap by a configurable amount so that a fact that
   straddles a chunk boundary is still retrievable from at least one of
   them.
"""

from __future__ import annotations

import re

from ..textproc import content_tokens, sentences
from .loaders import LoadedDocument, Page
from .models import OFFICIAL_AUTHORITIES, Chunk, Document

_PARA_SPLIT = re.compile(r"\n\s*\n")


def _split_long_block(text: str, max_chars: int) -> list[str]:
    """Split an oversized block on sentence boundaries."""

    if len(text) <= max_chars:
        return [text]

    out: list[str] = []
    buffer = ""
    for sentence in sentences(text):
        if not sentence.strip():
            continue
        if buffer and len(buffer) + len(sentence) + 1 > max_chars:
            out.append(buffer.strip())
            buffer = ""
        buffer = f"{buffer} {sentence}".strip()
        if len(buffer) >= max_chars:
            out.append(buffer.strip())
            buffer = ""
    if buffer.strip():
        out.append(buffer.strip())
    return out or [text[:max_chars]]


def _overlap_tail(text: str, overlap: int) -> str:
    """The tail of a chunk, starting at a whole block.

    The overlap exists so that a fact which straddles a boundary is
    still in one of the two chunks.  Taking the last *characters* cuts
    whatever it lands in half, and in a table of exam routines that half
    is a row: the passage was quoted as "26 Friday; Course Code: CSE401;
    Sec.: 19; Time: 10:30 AM - 12:30 PM", with the date and the row
    number gone, and the student was told the wrong thing with the right
    fields in it.

    So the overlap starts at the beginning of the last whole block that
    fits: the row is either there whole or not at all.
    """

    if not text or overlap <= 0:
        return ""
    blocks = [block for block in _PARA_SPLIT.split(text) if block.strip()]
    if not blocks:
        return text[-overlap:].strip()
    tail = ""
    for block in reversed(blocks):
        if len(block) > overlap and tail:
            break
        tail = f"{block}\n\n{tail}" if tail else block
        if len(tail) > overlap * 2:
            break
    return tail.strip()


def _pack(pages: list[Page], *, max_chars: int, overlap: int, min_chars: int) -> list[Page]:
    """Pack paragraphs into chunks of roughly ``max_chars`` characters."""

    chunks: list[Page] = []
    buffer = ""
    page_no = pages[0].page if pages else None
    section = pages[0].section if pages else None

    def flush() -> None:
        """Emit the buffer as a chunk.

        A fragment too small to stand on its own is folded into the
        previous chunk -- but only into one that sits at the *same*
        location.  Folding it into a chunk from a different section would
        file the text under a heading it does not belong to, and a
        citation is only worth anything if it names the right place.
        """

        nonlocal buffer
        body = buffer.strip()
        if body and len(body) >= min_chars:
            chunks.append(Page(text=body, page=page_no, section=section))
        elif body and chunks and chunks[-1].page == page_no and chunks[-1].section == section:
            # Too small on its own, but the previous chunk is in the same
            # place, so the two belong together.
            chunks[-1].text = f"{chunks[-1].text}\n\n{body}"
        elif body:
            # Small, and the previous chunk is somewhere else.  It gets
            # its own chunk rather than being misfiled or dropped.
            chunks.append(Page(text=body, page=page_no, section=section))
        buffer = ""

    for page in pages:
        blocks = [b.strip() for b in _PARA_SPLIT.split(page.text or "") if b.strip()]
        expanded: list[str] = []
        for block in blocks:
            expanded.extend(_split_long_block(block, max_chars))

        for block in expanded:
            location_changed = page.page != page_no or page.section != section
            if location_changed:
                # Location changed.  The buffer holds content from the
                # *previous* location, so it is flushed under that old
                # page/section before the location is switched.  Dropping it
                # instead would silently delete every paragraph that sat
                # before a section heading.
                if buffer:
                    flush()
                    buffer = ""
                page_no = page.page
                section = page.section
            elif buffer and len(buffer) + len(block) + 2 > max_chars:
                flush()
                if overlap > 0 and chunks:
                    buffer = _overlap_tail(chunks[-1].text, overlap)
            buffer = f"{buffer}\n\n{block}".strip() if buffer else block

    flush()
    return chunks


def chunk_document(
    document: Document,
    loaded: LoadedDocument,
    *,
    max_chars: int = 900,
    overlap: int = 150,
    min_chars: int = 80,
) -> list[Chunk]:
    """Turn a loaded document into retrievable, citable chunks.

    The words of the **name** of the student's own document go into the
    chunk's tokens as well as the words of the chunk itself.  A
    document the student uploaded is named by them ("LAB Exam
    routine"), and that name is the only way to refer to it: "my lab
    exam routine" has to find the rows of the routine, and the rows do
    not repeat the name in every line.  Without the name in the index
    the document is unfindable by the only words the student used for
    it.

    The name of a *collected* page is not searched for.  Those names
    were chosen by the collector -- "Curriculum - Department of
    Electrical & Electronic Engineering" -- and they are long and
    general, so putting them into the index made every question that
    mentioned "department" match them.  Measured on the 160-question
    benchmark, it let three more unanswerable questions reach the
    model and answered no extra question, so it was left out.
    """

    if not loaded.pages:
        return []

    packed = _pack(loaded.pages, max_chars=max_chars, overlap=overlap, min_chars=min_chars)

    # The name's words are searched for, but they are not part of the
    # text the model is shown: the text is what the document says, and
    # the name is a label on top of it.
    name_tokens: list[str] = []
    if (document.authority or "").strip().lower() not in OFFICIAL_AUTHORITIES:
        name_tokens = content_tokens(document.title)

    chunks: list[Chunk] = []
    for ordinal, page in enumerate(packed):
        text = re.sub(r"[ \t]+", " ", page.text).strip()
        if not text:
            continue
        # The other names this document is known by are part of the
        # passage, not a footnote about it: the student uploaded the
        # same file twice, once as "CSE Weekend FINAL Schedule - Fall
        # 2026 (theory)" and once as "LAB Exam routine CSE", and only
        # one of those names says "theory".  A question that says
        # "theory" has to find the passage, and the model has to be
        # able to call it what the student called it.
        if document.alt_titles:
            text = (
                text
                + "\n\n**Also filed as:** "
                + "; ".join(document.alt_titles)
            )
        # The section heading **is** searched for, for every document.  It
        # is a heading the university wrote on the page -- "Required
        # Documents at Time of Admission", "Minimum Grade Requirement"
        # -- and the words in it are the words a student uses to ask for
        # that part of the page.  Without it a question about the
        # admission requirements could not find the section about the
        # admission requirements, because the paragraph underneath it
        # does not repeat the word "requirements".
        section_tokens = content_tokens(page.section or "")
        chunk_id = f"{document.doc_id}#{ordinal:04d}"
        chunks.append(
            Chunk(
                chunk_id=chunk_id,
                doc_id=document.doc_id,
                title=document.title,
                text=text,
                ordinal=ordinal,
                page=page.page,
                section=page.section,
                source_type=document.source_type,
                authority=document.authority,
                url=document.url,
                alt_urls=list(document.alt_urls),
                alt_titles=list(document.alt_titles),
                tokens=content_tokens(text) + name_tokens + section_tokens,
            )
        )
    return chunks
