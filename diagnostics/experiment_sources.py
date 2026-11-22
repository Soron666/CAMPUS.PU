"""How much does the size of the prompt actually cost?

The measurement that started this: a 2 051-token prompt took 28-33
seconds to *read* (the prefill), and the same prompt sent a second
time took 151 milliseconds.  The server keeps the whole prompt, not
its common prefix, so there is nothing to reuse between two different
questions: every question makes the model read its prompt again, at
about seventy tokens a second on this CPU.

So the only lever on the reading time is **fewer tokens**, and the
prompt is made of three things: the sources, the question, and the
instructions.  The question and the instructions are fixed by the
project's rules.  The sources are not -- the number of them is a
setting.

This script times the *whole* question -- retrieval, gate, prompt,
model, citations -- with three, four and five sources, alternating
between them so that a slow minute on the machine cannot favour one
setting over another.
"""

from __future__ import annotations

import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from campus_pu.config import Settings  # noqa: E402
from campus_pu.corpus.store import IndexStore  # noqa: E402
from campus_pu.grounding.answerer import build_assistant  # noqa: E402
from campus_pu.llm.provider import build_provider  # noqa: E402
from campus_pu.retrieval.hybrid import HybridRetriever  # noqa: E402

QUESTIONS = [
    "What is the tuition fee for the BSc in CSE programme?",
    "How many credit hours does the BSc in CSE curriculum have?",
    "Who is the chairman of the Department of Computer Science and Engineering?",
    "What are the admission requirements for undergraduate programmes?",
    "How much does a meal cost in the university canteen?",
    "What are the core values of Presidency University?",
]


def main() -> int:
    settings = Settings.from_env()
    settings.llm_provider = "ollama"

    index = IndexStore(settings).load()
    retriever = HybridRetriever(index, settings)
    provider = build_provider(settings)

    settings.max_sources_shown = 5
    assistant = build_assistant(settings, retriever, provider)

    # How long is the prompt, really?
    print("prompt size by number of sources")
    for count in (3, 4, 5):
        settings.max_sources_shown = count
        prepared = assistant._prepare(QUESTIONS[0])
        print(f"  {count} sources: {len(prepared.prompt):>5} characters")
    print()

    timings: dict[int, list[float]] = {3: [], 4: [], 5: []}
    tokens: dict[int, int] = {3: 0, 4: 0, 5: 0}

    for round_number in range(2):
        for count in (5, 4, 3):
            settings.max_sources_shown = count
            for question in QUESTIONS:
                started = time.perf_counter()
                prepared = assistant._prepare(question)
                tokens[count] += len(prepared.prompt)
                answer = assistant.ask(question)
                elapsed = (time.perf_counter() - started) * 1000
                timings[count].append(elapsed)
                print(
                    f"  round {round_number} sources={count} "
                    f"{elapsed / 1000:6.1f} s  {'refused' if answer.refused else 'answered':<8}"
                    f"{question[:38]}"
                )

    print("\nsummary")
    for count in (5, 4, 3):
        rows = timings[count]
        print(
            f"  {count} sources: mean {statistics.mean(rows) / 1000:6.1f} s   "
            f"median {statistics.median(rows) / 1000:6.1f} s   "
            f"prompt {tokens[count] / len(rows):6.0f} chars"
        )
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())
