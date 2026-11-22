"""Why did some documents produce no chunks?

Prints the extracted blocks of the documents that the index build reported
as "produced no chunks", so the reason can be seen rather than guessed at.

Run:
    python diagnostics/why_no_chunks.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from campus_pu.corpus.loaders import load_document
from campus_pu.corpus.pipeline import discover_documents
from campus_pu.config import Settings


def main() -> int:
    settings = Settings.from_env()
    for path in discover_documents(Path(settings.corpus_dir)):
        try:
            loaded = load_document(path)
        except Exception as error:  # noqa: BLE001
            print(f"! {path.name}: {type(error).__name__}: {error}")
            continue
        if not loaded.pages:
            continue
        title = (loaded.title or "").split(" - ")[0].split(" \u00b7 ")[0].strip()
        if title.lower() != "admissions":
            continue
        blocks = [pg for pg in loaded.pages if pg.text.strip()]
        print("=" * 78)
        print(f"{path.name}   title={title!r}  blocks={len(blocks)}")
        for index, page in enumerate(blocks):
            body = " ".join(page.text.split())
            print(f"  [{index:3d}] sec={str(page.section)[:40]!r:45} {body[:95]!r}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
