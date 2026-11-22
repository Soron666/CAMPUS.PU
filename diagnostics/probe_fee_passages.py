"""What are the passages for the fee question, and are they different pages?"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from campus_pu.config import Settings  # noqa: E402
from campus_pu.corpus.store import IndexStore  # noqa: E402
from campus_pu.retrieval.hybrid import HybridRetriever  # noqa: E402

QUESTIONS = [
    "What is the tuition fee for the BSc in CSE programme?",
    "How many credit hours does the BSc in CSE curriculum have?",
]


def main() -> int:
    settings = Settings.from_env()
    index = IndexStore(settings).load()
    retriever = HybridRetriever(index, settings)

    for question in QUESTIONS:
        print(f"\n=== {question}")
        result = retriever.search(question)
        for number, hit in enumerate(result.hits, start=1):
            text = " ".join(hit.chunk.text.split())
            print(
                f"  {number}. score {hit.score:.4f}  {hit.chunk.doc_id[:40]:<42} "
                f"{text[:80]!r}"
            )
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())
