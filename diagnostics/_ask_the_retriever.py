"""What does the retriever find for a question about the exams?

The student asked "which exam is next" and was told the university
documents did not hold the answer -- while the exam schedule PDF was
in the corpus the whole time, with every date in it ("Date: 4 January 27
Friday").  So this asks the retriever itself, and prints the passages
it ranked, so that a ranking that misses the document can be seen
rather than guessed at.

Usage:
    python diagnostics/_ask_the_retriever.py
"""

from __future__ import annotations

import pathlib
import sys

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
sys.path.insert(0, str(INSTALL))

from campus_pu.config import Settings  # noqa: E402
from campus_pu.corpus.store import IndexStore  # noqa: E402
from campus_pu.retrieval.hybrid import HybridRetriever  # noqa: E402

QUERIES = [
    "which exam is next",
    "what exam do i have from 4th december",
    "exam schedule",
    "exam date",
    "final examination schedule",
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
        for hit in result.hits[:6]:
            title = getattr(hit.chunk, "title", "")
            text = (getattr(hit.chunk, "text", "") or "").replace("\n", " ")[:110]
            print(f"  {hit.score:7.4f}  {title[:46]:46} | {text}")
        print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
