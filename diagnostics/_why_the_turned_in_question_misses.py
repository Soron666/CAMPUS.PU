"""Why does "CSE403.17 i have turned in" answer with schedules?

The question asks about a piece of work the student has handed in, and
the answer was the register checked against the schedules -- the exam
rows, not the assignment.  This prints what the question is made of
and what the retriever offers for it, so that the reason is seen.

Usage:
    python diagnostics/_why_the_turned_in_question_misses.py
"""

from __future__ import annotations

import pathlib
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
sys.path.insert(0, str(INSTALL))

QUESTION = "CSE403.17 i have turned in"


def main() -> int:
    from campus_pu import bilingual
    from campus_pu.config import Settings
    from campus_pu.retrieval.hybrid import HybridRetriever
    from campus_pu.textproc import content_tokens

    print("question:", QUESTION)
    print("content tokens:", content_tokens(QUESTION))
    print(
        "question words:",
        sorted({t for t in content_tokens(QUESTION) if t in bilingual.QUESTION_WORDS}),
    )

    settings = Settings.from_env()
    retriever = HybridRetriever(settings.index_dir, settings)
    hits = retriever.search(QUESTION, limit=12)
    print("--- the passages the retriever offers ---")
    for hit in hits:
        chunk = hit.chunk
        print(
            f"  {chunk.doc_id:28} | {chunk.title[:44]:44} | "
            f"{str(chunk.text)[:80]!r}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
