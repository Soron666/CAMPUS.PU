"""Where does the time in an answer actually go?

An answer that takes sixteen seconds is a bad experience, and the fix
depends entirely on which part is slow.  Three candidates:

* **retrieval** -- BM25, the dense channel, the fusion;
* **prefill** -- the model reading the prompt, which on a CPU is the
  prompt's token count multiplied by the machine's prompt speed;
* **generation** -- the model writing the answer, token by token.

Ollama reports all three timings, so they are read rather than guessed.
The question this script answers is: how many of the sixteen seconds are
the prompt, and how many are the answer.
"""

from __future__ import annotations

import json
import statistics
import sys
import time
import urllib.request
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
    "What is the Wi-Fi password on campus?",
]


def ollama_timings(host: str, model: str, prompt: str, system: str = "") -> dict:
    """Ask Ollama for the answer and keep its own timings."""

    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})
    payload = json.dumps(
        {
            "model": model,
            "messages": messages,
            "stream": False,
            "options": {"temperature": 0.1, "num_predict": 900},
        }
    ).encode("utf-8")
    request = urllib.request.Request(
        f"{host}/api/chat", data=payload, headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(request, timeout=600) as response:
        body = json.loads(response.read().decode("utf-8"))
    return {
        "prompt_tokens": body.get("prompt_eval_count", 0),
        "prompt_ms": body.get("prompt_eval_duration", 0) / 1_000_000,
        "answer_tokens": body.get("eval_count", 0),
        "answer_ms": body.get("eval_duration", 0) / 1_000_000,
        "total_ms": body.get("total_duration", 0) / 1_000_000,
    }


def main() -> int:
    settings = Settings.from_env()
    settings.llm_provider = "ollama"
    settings.llm_model = settings.llm_model or "gemma3:1b"

    index = IndexStore(settings).load()
    retriever = HybridRetriever(index, settings)
    assistant = build_assistant(settings, retriever, build_provider(settings))

    print(f"model: {settings.llm_model}   host: {settings.ollama_host}")
    print(f"sources shown: {settings.max_sources_shown}\n")

    rows = []
    for question in QUESTIONS:
        # -- retrieval alone --
        started = time.perf_counter()
        prepared = assistant._prepare(question)
        retrieval_ms = (time.perf_counter() - started) * 1000

        # -- the model, with Ollama's own timings --
        timings = ollama_timings(
            settings.ollama_host, settings.llm_model, prepared.prompt
        )
        timings["retrieval_ms"] = retrieval_ms
        timings["question"] = question
        timings["refused"] = not prepared.search.sufficient
        rows.append(timings)
        print(
            f"  {question[:44]:<46} prompt {timings['prompt_tokens']:>5} tok  "
            f"prefill {timings['prompt_ms']:>6.0f} ms  "
            f"answer {timings['answer_tokens']:>4} tok  "
            f"gen {timings['answer_ms']:>6.0f} ms  "
            f"total {timings['total_ms']:>6.0f} ms"
        )

    def mean(name: str) -> float:
        return statistics.mean(row[name] for row in rows)

    print("\nmeans over these questions")
    print(f"  prompt tokens      : {mean('prompt_tokens'):>8.0f}")
    print(f"  prefill            : {mean('prompt_ms'):>8.0f} ms")
    print(f"  answer tokens      : {mean('answer_tokens'):>8.0f}")
    print(f"  generation         : {mean('answer_ms'):>8.0f} ms")
    print(f"  model total        : {mean('total_ms'):>8.0f} ms")
    print(f"  retrieval          : {mean('retrieval_ms'):>8.0f} ms")
    print(f"  prompt share       : {100 * mean('prompt_ms') / mean('total_ms'):>8.1f} %")
    print(f"  answer share       : {100 * mean('answer_ms') / mean('total_ms'):>8.1f} %")

    out = Path(__file__).resolve().parent / "latency_probe.json"
    out.write_text(json.dumps(rows, indent=2), encoding="utf-8")
    print(f"\nwritten to {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
