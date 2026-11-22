"""Does the passage count change what the model says about the fee?

The browser check asked "What is the tuition fee for the BSc in CSE
programme?" and, with four passages, the model answered about the BSc
in **EEE** -- a different programme's row of the same table.  That is
the kind of answer a student would act on, so it matters whether the
fourth passage is what made the difference.

This asks the same question several times with four passages and with
five, on the same machine, and prints the answers side by side.  The
model is stochastic, so a single answer settles nothing; the counts
do.
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from campus_pu.config import Settings  # noqa: E402
from campus_pu.corpus.store import IndexStore  # noqa: E402
from campus_pu.grounding.answerer import build_assistant  # noqa: E402
from campus_pu.llm.provider import build_provider  # noqa: E402
from campus_pu.retrieval.hybrid import HybridRetriever  # noqa: E402

QUESTION = "What is the tuition fee for the BSc in CSE programme?"
ROUNDS = 8


def main() -> int:
    settings = Settings.from_env()
    settings.llm_provider = "ollama"

    index = IndexStore(settings).load()
    retriever = HybridRetriever(index, settings)
    assistant = build_assistant(settings, retriever, build_provider(settings))

    for count in (4, 5):
        settings.max_sources_shown = count
        right = 0
        total_named = 0
        started = time.perf_counter()
        print(f"\n--- {count} passages")
        for _ in range(ROUNDS):
            answer = assistant.ask(QUESTION)
            text = " ".join(answer.text.split())
            has_figure = "4,700" in text or "4700" in text
            has_label = "Credit" in text or "Fee" in text or text.count("|") >= 2
            names_cse = "CSE" in text and "EEE" not in text
            good = has_figure and has_label and names_cse
            right += 1 if good else 0
            total_named += 1 if ("7,29,800" in text or "7,47,800" in text) else 0
            print(f"  [{'good ' if good else 'WRONG'}] {text[:130]}")
        elapsed = (time.perf_counter() - started) / ROUNDS
        print(
            f"  {right}/{ROUNDS} named the CSE per-credit fee; "
            f"{total_named}/{ROUNDS} gave the total; {elapsed:.1f} s a question"
        )
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())
