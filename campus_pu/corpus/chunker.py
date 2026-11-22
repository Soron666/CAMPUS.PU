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
from .models import Chunk, Document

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
                    tail = chunks[-1].text[-overlap:]
                    buffer = tail.strip()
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
    """Turn a loaded document into retrievable, citable chunks."""

    if not loaded.pages:
        return []

    packed = _pack(loaded.pages, max_chars=max_chars, overlap=overlap, min_chars=min_chars)

    chunks: list[Chunk] = []
    for ordinal, page in enumerate(packed):
        text = re.sub(r"[ \t]+", " ", page.text).strip()
        if not text:
            continue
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
                tokens=content_tokens(text),
            )
        )
    return chunks
