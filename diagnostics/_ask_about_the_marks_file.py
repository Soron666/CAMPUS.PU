"""What does the retriever find for a question about the marks sheet?

The file the teacher posted is in the corpus now, and the answer quoted
the file's **header** -- "This is the file ... and this is what it
says" -- instead of the rows inside it.  The rows are there: the
student's own line says the mark.

So this asks the retriever itself and prints the passages it ranked,
so that what is missing is seen rather than guessed at.

Usage:
    python diagnostics/_ask_about_the_marks_file.py
"""

from __future__ import annotations

import pathlib
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
sys.path.insert(0, str(INSTALL))

from campus_pu.config import Settings  # noqa: E402
from campus_pu.corpus.store import IndexStore  # noqa: E402
from campus_pu.retrieval.hybrid import HybridRetriever  # noqa: E402

QUERIES = [
    "CSE403 marks",
    "my marks 403",
    "CSE403 mid exam mark",
    "241000001",
]


def main() -> int:
    settings = Settings.from_env()
    store = IndexStore(settings)
    index = store.load()
    retriever = HybridRetriever(index, settings)
    print("the dense half is off because:", retriever.dense_disabled_reason or "(it is on)")

    for query in QUERIES:
        print("=" * 74)
        print("Q:", query)
        print("=" * 74)
        result = retriever.search(query)
        for hit in result.hits[:8]:
            chunk = hit.chunk
            title = getattr(chunk, "title", "")
            text = (getattr(chunk, "text", "") or "").replace("\n", " ")[:150]
            print(f"  {hit.score:7.4f}  {getattr(chunk, 'chunk_id', '')}  {title[:40]:40} | {text}")
        print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
