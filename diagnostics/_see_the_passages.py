"""What does the retriever offer for the student's own questions?

This prints the passages the retriever gives for a question, with the
chunk they came from, so that what the answering layer is shown can be
seen.

Usage:
    python diagnostics/_see_the_passages.py "mid exam suggestions"
"""

from __future__ import annotations

import pathlib
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
sys.path.insert(0, str(INSTALL))

QUESTIONS = [
    "mid exam suggestions",
    "CSE403.17 i have turned in",
    "my completed assignments",
]


def main() -> int:
    from campus_pu.config import Settings
    from campus_pu.corpus.store import IndexStore
    from campus_pu.retrieval.hybrid import HybridRetriever

    settings = Settings.from_env()
    index = IndexStore(settings).load()
    retriever = HybridRetriever(index, settings)

    questions = sys.argv[1:] or QUESTIONS
    for question in questions:
        print("=" * 74)
        print("Q:", question)
        result = retriever.search(question)
        for hit in result.hits[:8]:
            chunk = hit.chunk
            print(
                f"  ord={str(chunk.ordinal):4} "
                f"sec={str(chunk.section)[:30]:30} "
                f"{str(chunk.text)[:70]!r}"
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
