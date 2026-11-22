"""One model or the other: what does the choice cost and what does it buy?

The latency probe said that about 60% of an answer is the model
writing it, and a 1B model on a four-core laptop writes at about
fifteen tokens a second.  That is not a bug to be fixed; it is the
speed of the machine.  The only way to a faster answer is a smaller
model, and the only question is what it costs in quality.

So this script runs the same questions through each installed model and
prints, for each: the time to the first token, the total time, the
number of tokens written, and the answer itself -- because a speed
comparison without the answers is a comparison of nothing.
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
from campus_pu.grounding.answerer import SYSTEM_PROMPT, build_assistant  # noqa: E402
from campus_pu.llm.provider import build_provider  # noqa: E402
from campus_pu.retrieval.hybrid import HybridRetriever  # noqa: E402

QUESTIONS = [
    "What is the credit distribution of the BSc in CSE programme?",
    "What are the admission requirements for undergraduate programmes?",
    "Who is the chairman of the Department of Computer Science and Engineering?",
    "What is the library fine for a late book?",
]


def ask(model: str, host: str, prompt: str, system: str) -> dict:
    payload = json.dumps(
        {
            "model": model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": prompt},
            ],
            "stream": False,
            "options": {"temperature": 0.1, "num_predict": 400},
            "keep_alive": "10m",
        }
    ).encode("utf-8")
    request = urllib.request.Request(
        f"{host}/api/chat", data=payload, headers={"Content-Type": "application/json"}
    )
    started = time.perf_counter()
    with urllib.request.urlopen(request, timeout=900) as response:
        body = json.loads(response.read().decode("utf-8"))
    wall_ms = (time.perf_counter() - started) * 1000
    return {
        "wall_ms": wall_ms,
        "prompt_tokens": body.get("prompt_eval_count", 0),
        "prefill_ms": body.get("prompt_eval_duration", 0) / 1_000_000,
        "answer_tokens": body.get("eval_count", 0),
        "gen_ms": body.get("eval_duration", 0) / 1_000_000,
        "text": body.get("message", {}).get("content", ""),
    }


def main() -> int:
    settings = Settings.from_env()
    index = IndexStore(settings).load()
    retriever = HybridRetriever(index, settings)
    assistant = build_assistant(settings, retriever, build_provider(settings))

    models = sys.argv[1:] or ["gemma3:1b", "qwen2.5:0.5b"]
    prompts = {
        question: assistant._prepare(question).prompt for question in QUESTIONS
    }

    # Warm every model first, so that no question is answered by a
    # model that is still being loaded.
    for model in models:
        ask(model, settings.ollama_host, "warm", "")

    results: dict[str, list[dict]] = {}
    for model in models:
        rows = []
        for question in QUESTIONS:
            row = ask(model, settings.ollama_host, prompts[question], SYSTEM_PROMPT)
            row["question"] = question
            rows.append(row)
            print(f"  {model:<18} {row['wall_ms']:>7.0f} ms   {question[:40]}")
        results[model] = rows

    print()
    for model, rows in results.items():
        def mean(key: str) -> float:
            return statistics.mean(row[key] for row in rows)

        print(f"  {model}")
        print(f"      mean wall      {mean('wall_ms'):>7.0f} ms")
        print(f"      worst wall     {max(r['wall_ms'] for r in rows):>7.0f} ms")
        print(f"      prompt tokens  {mean('prompt_tokens'):>7.0f}")
        print(f"      prefill        {mean('prefill_ms'):>7.0f} ms")
        print(f"      answer tokens  {mean('answer_tokens'):>7.0f}")
        print(f"      generation     {mean('gen_ms'):>7.0f} ms")
        print()

    print("the answers")
    for model, rows in results.items():
        print(f"\n  {model}")
        for row in rows:
            print(f"    Q: {row['question']}")
            print(f"    A: {row['text'].strip()[:400]}")

    out = Path(__file__).resolve().parent / "model_comparison.json"
    out.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(f"\nwritten to {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
