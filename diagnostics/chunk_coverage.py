"""Measure how much document text survives chunking.

The chunker must not silently drop content: every paragraph of a document
has to end up in some chunk, otherwise a fact the student taught the
assistant simply cannot be retrieved and cited.

This script loads every corpus document, chunks it, and compares the
characters in the loaded document with the characters in the resulting
chunks.  It reports the worst documents by loss.

Run:
    python diagnostics/chunk_coverage.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from campus_pu.config import Settings
from campus_pu.corpus.chunker import chunk_document
from campus_pu.corpus.loaders import load_document
from campus_pu.corpus.models import Document
from campus_pu.corpus.pipeline import discover_documents


def main() -> int:
    settings = Settings.from_env()
    corpus = Path(settings.corpus_dir)
    files = discover_documents(corpus)
    if not files:
        print(f"no documents found under {corpus}")
        return 1

    rows = []
    total_doc_chars = 0
    total_chunk_chars = 0

    for path in files:
        try:
            loaded = load_document(path)
        except Exception as error:  # noqa: BLE001
            print(f"  ! {path.name}: {type(error).__name__}: {error}")
            continue
        if not loaded.pages:
            continue

        doc_chars = sum(len(page.text or "") for page in loaded.pages)
        document = Document(
            doc_id=path.stem,
            title=loaded.title,
            path=str(path),
            source_type=loaded.source_type,
        )
        chunks = chunk_document(document, loaded)

        chunk_chars = sum(len(chunk.text) for chunk in chunks)
        total_doc_chars += doc_chars
        total_chunk_chars += chunk_chars
        loss = 1.0 - (chunk_chars / doc_chars) if doc_chars else 0.0
        rows.append((loss, doc_chars, chunk_chars, len(chunks), path.name))

    rows.sort(reverse=True)
    print(f"{'loss%':>7}  {'doc chars':>10}  {'chunk chars':>11}  {'chunks':>6}  document")
    for loss, doc_chars, chunk_chars, count, name in rows[:20]:
        print(f"{loss * 100:6.1f}%  {doc_chars:10d}  {chunk_chars:11d}  {count:6d}  {name}")
    print()
    print(f"documents            : {len(rows)}")
    print(f"document characters  : {total_doc_chars}")
    print(f"chunk characters     : {total_chunk_chars}")
    if total_doc_chars:
        print(f"overall loss         : {(1 - total_chunk_chars / total_doc_chars) * 100:.1f}%")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
