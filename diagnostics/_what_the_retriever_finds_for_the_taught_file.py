"""What does the retriever find for a question about the taught file?

The upload worked and the answer quoted the document -- for a question
that used the document's own words.  A question that says the same
thing in other words found nothing at all, and the student was told
the record did not hold it.  So the retriever is asked directly, and
the candidates it holds are printed.

    "C:\\Users\\Rasel-HR\\Desktop\\CAMPUS.PU (7)\\CAMPUS.PU\\.venv\\Scripts\\python.exe" ^
        diagnostics\\_what_the_retriever_finds_for_the_taught_file.py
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

THE_QUESTIONS = [
    "What does the Zibrandt protocol fill the reservoir at?",
    "How fast does the reservoir fill, and what should I write about it?",
    "What did the teacher say about pumping water into the reservoir?",
    "How fast is the water pumped into the reservoir?",
]


def main() -> int:
    settings = Settings.from_env()
    store = IndexStore(settings)
    index = store.load()
    retriever = HybridRetriever(index, settings)
    for question in THE_QUESTIONS:
        print("=" * 72)
        print("##", question)
        print("=" * 72)
        result = retriever.search(question)
        print("enough:", result.sufficient, "| hits:", len(result.hits))
        for hit in result.hits[:8]:
            chunk = hit.chunk
            print(
                f"  {hit.score:.4f} | {chunk.title} | "
                f"{getattr(chunk, 'authority', '')} | {str(chunk.text)[:90]!r}"
            )
        print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

