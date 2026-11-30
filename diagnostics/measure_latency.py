"""How long does an answer take, end to end, as it ships?

The question behind this script is the student's: *the reply is too
slow*.  The answer has to be measured on the path that is actually
used -- retrieval, the gate, the prompt, the model, the citation check
-- and not on a bench that only times the model.

Three things are reported for every run:

* the **wall clock** of the whole question, which is what the student
  waits;
* the **first token**, which is what the student sees first, because
  the answer streams;
* whether the model was **already in memory**, because a question that
  arrives after a pause pays for loading the model, and a question that
  arrives straight after the last one does not.

The script is run twice: once with a cold model (the first question
after a pause) and once warm, because those are two different
experiences and the fix for them is the same one -- the model is kept
in memory between questions.
"""

from __future__ import annotations

import json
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
    "What is the credit distribution of the BSc in CSE programme?",
    "What are the admission requirements for undergraduate programmes?",
    "What is the tuition fee for the BSc in CSE programme?",
    "Who is the chairman of the Department of Computer Science and Engineering?",
    "What is the library fine for a late book?",
    "How many faculty members are there in the CSE department?",
    "What is the Wi-Fi password on campus?",
    "What is the deadline for the semester fee payment?",
]


def run(assistant, question: str) -> dict:
    """One question, timed the way a student experiences it."""

    started = time.perf_counter()
    first_token_ms = 0.0
    answer = None
    for event in assistant.ask_stream(question):
        if event.get("type") == "delta" and not first_token_ms:
            first_token_ms = (time.perf_counter() - started) * 1000
        if event.get("type") == "done":
            answer = event["answer"]
    wall_ms = (time.perf_counter() - started) * 1000
    return {
        "question": question,
        "wall_ms": wall_ms,
        "first_token_ms": first_token_ms,
        "refused": bool(answer and answer.get("refused")),
        "answer_tokens": len((answer or {}).get("answer", "").split()),
    }


def summarise(rows: list[dict]) -> dict:
    walls = [row["wall_ms"] for row in rows]
    firsts = [row["first_token_ms"] for row in rows if row["first_token_ms"]]
    return {
        "n": len(rows),
        "mean_wall_ms": round(statistics.mean(walls), 1),
        "median_wall_ms": round(statistics.median(walls), 1),
        "worst_wall_ms": round(max(walls), 1),
        "mean_first_token_ms": round(statistics.mean(firsts), 1) if firsts else 0.0,
        "refused": sum(1 for row in rows if row["refused"]),
    }


def main() -> int:
    settings = Settings.from_env()
    # The model that answers is Gemini, so the measurement is pinned to
    # it: an "auto" run on a machine with no key would measure the
    # offline answerer, which says nothing about the latency a student
    # waits through.
    settings.llm_provider = "gemini"

    index = IndexStore(settings).load()
    retriever = HybridRetriever(index, settings)
    assistant = build_assistant(settings, retriever, build_provider(settings))

    print(f"model      : {settings.llm_model or '(the Gemini default)'}")
    print(f"max tokens : {settings.llm_max_tokens}")
    print(f"stop on repetition : {settings.llm_stop_on_repetition}")
    print(f"sources shown     : {settings.max_sources_shown}\n")

    print("cold -- the first question after a pause")
    cold = run(assistant, QUESTIONS[0])
    print(
        f"  wall {cold['wall_ms']:>8.0f} ms   first token "
        f"{cold['first_token_ms']:>8.0f} ms   refused={cold['refused']}"
    )

    print("\nwarm -- the questions that follow")
    warm = [run(assistant, question) for question in QUESTIONS]
    for row in warm:
        print(
            f"  wall {row['wall_ms']:>8.0f} ms   first token "
            f"{row['first_token_ms']:>8.0f} ms   "
            f"{'refused' if row['refused'] else 'answered':<9} "
            f"{row['question'][:40]}"
        )

    summary = {
        "cold": summarise([cold]),
        "warm": summarise(warm),
        "model": settings.llm_model,
        "max_tokens": settings.llm_max_tokens,
        "rows": warm,
    }
    print("\nsummary")
    for name in ("cold", "warm"):
        block = summary[name]
        print(
            f"  {name:<5} mean {block['mean_wall_ms']:>8.0f} ms   "
            f"median {block['median_wall_ms']:>8.0f} ms   "
            f"worst {block['worst_wall_ms']:>8.0f} ms   "
            f"first token {block['mean_first_token_ms']:>8.0f} ms   "
            f"refused {block['refused']}/{block['n']}"
        )

    out = Path(__file__).resolve().parent / "latency_measured.json"
    out.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"\nwritten to {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
