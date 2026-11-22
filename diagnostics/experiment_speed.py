"""What would make the answer faster, and what would it cost?

The latency probe said where the time goes: about 38% in reading the
prompt and 60% in writing the answer, with the retrieval negligible.
So there are two levers -- a smaller prompt and a smaller answer -- and
this script measures both, against the same questions, so that the
speed-up is a measurement rather than an intention.

Three settings are compared:

* **as shipped** -- the prompt as it is, and up to 900 tokens of answer;
* **a shorter answer** -- the same prompt, but the answer capped at 320
  tokens, which is about four times the length of a real answer;
* **a shorter answer and a shorter prompt** -- both, with each passage
  trimmed to 90 tokens for the prompt, which is where the model's
  attention actually goes.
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
from campus_pu.llm.prompts import build_grounded_prompt  # noqa: E402
from campus_pu.llm.provider import build_provider  # noqa: E402
from campus_pu.retrieval.hybrid import HybridRetriever  # noqa: E402

QUESTIONS = [
    "What is the credit distribution of the BSc in CSE programme?",
    "What are the admission requirements for undergraduate programmes?",
    "What is the tuition fee for the BSc in CSE programme?",
    "Who is the chairman of the Department of Computer Science and Engineering?",
    "What is the library fine for a late book?",
    "What is the exam schedule for the semester?",
]


def ask(host: str, model: str, prompt: str, system: str, num_predict: int) -> dict:
    payload = json.dumps(
        {
            "model": model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": prompt},
            ],
            "stream": False,
            "options": {"temperature": 0.1, "num_predict": num_predict},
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
        "prompt_tokens": body.get("prompt_eval_count", 0),
        "prefill_ms": body.get("prompt_eval_duration", 0) / 1_000_000,
        "answer_tokens": body.get("eval_count", 0),
        "gen_ms": body.get("eval_duration", 0) / 1_000_000,
        "total_ms": body.get("total_duration", 0) / 1_000_000,
        "wall_ms": wall_ms,
        "text": body.get("message", {}).get("content", ""),
    }


def trim(prompt: str, limit: int = 90) -> str:
    """A prompt with each source passage shortened.

    The full passage stays in the citation; only what the model reads
    is shortened, because the model reading 400 tokens of a fee
    schedule is not what answers the question.
    """

    lines = prompt.split("\n")
    out: list[str] = []
    in_source = False
    for line in lines:
        if line.startswith("SOURCES:"):
            in_source = True
        elif line.startswith("END SOURCES"):
            in_source = False
        if in_source and not line.startswith("[S"):
            words = line.split()
            if len(words) > limit:
                line = " ".join(words[:limit]) + " ..."
        out.append(line)
    return "\n".join(out)


def main() -> int:
    settings = Settings.from_env()
    settings.llm_provider = "ollama"
    settings.llm_model = settings.llm_model or "gemma3:1b"

    index = IndexStore(settings).load()
    retriever = HybridRetriever(index, settings)
    assistant = build_assistant(settings, retriever, build_provider(settings))

    system = __import__(
        "campus_pu.grounding.answerer", fromlist=["SYSTEM_PROMPT"]
    ).SYSTEM_PROMPT

    settings_cases = {
        "as shipped": (900, False),
        "shorter answer (320)": (320, False),
        "shorter answer + shorter prompt": (320, True),
    }

    results: dict[str, list[dict]] = {name: [] for name in settings_cases}

    for question in QUESTIONS:
        prepared = assistant._prepare(question)
        for name, (num_predict, short_prompt) in settings_cases.items():
            prompt = prepared.prompt
            if short_prompt:
                prompt = trim(prompt)
            row = ask(
                settings.ollama_host, settings.llm_model, prompt, system, num_predict
            )
            row["question"] = question
            results[name].append(row)
        print(f"  done: {question[:50]}")

    print()
    for name, rows in results.items():
        def mean(key: str) -> float:
            return statistics.mean(row[key] for row in rows)

        print(f"  {name}")
        print(f"      prompt tokens   {mean('prompt_tokens'):>8.0f}")
        print(f"      prefill         {mean('prefill_ms'):>8.0f} ms")
        print(f"      answer tokens   {mean('answer_tokens'):>8.0f}")
        print(f"      generation      {mean('gen_ms'):>8.0f} ms")
        print(f"      model total     {mean('total_ms'):>8.0f} ms")
        print(f"      wall            {mean('wall_ms'):>8.0f} ms")
        print(f"      worst wall      {max(row['wall_ms'] for row in rows):>8.0f} ms")
        print()

    out = Path(__file__).resolve().parent / "speed_experiment.json"
    out.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(f"written to {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
