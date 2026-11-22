"""Which lever actually makes it faster?

Four candidates, measured on the same questions against the same model:

* **keep_alive** -- Ollama unloads a model after five minutes of quiet.
  A student who asks a question every ten minutes pays the model load
  on every question, and the load happens *before* the first token, so
  it is felt even though it is not generation.
* **num_ctx** -- the size of the KV cache.  A smaller cache is less
  memory to move per token, and on a CPU that matters.
* **trimmed sources** -- the passages shortened for the prompt, which
  is where the prompt's tokens are.
* **the answer cap** -- how many tokens the model is allowed to write.

The point of measuring them together is that they are not independent:
a shorter prompt makes the prefill shorter *and* leaves more room, and
the effects do not simply add up.
"""

from __future__ import annotations

import json
import re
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
    "What is the tuition fee for the BSc in CSE programme?",
    "Who is the chairman of the Department of Computer Science and Engineering?",
    "What is the library fine for a late book?",
]


def trim_sources(prompt: str, words: int) -> str:
    """Shorten each source passage to ``words`` words.

    The whole passage stays in the citation; only what the model reads
    is shortened.  The blocks are found by their labels, because a
    passage contains blank lines of its own and splitting on those
    would cut the passages in half.
    """

    matches = list(re.finditer(r"^\[S\d+\]$", prompt, flags=re.M))
    if not matches:
        return prompt
    out = list(prompt)
    for index, match in enumerate(matches):
        start = match.end()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(prompt)
        body = prompt[start:end]
        words_in_body = body.split()
        if len(words_in_body) <= words:
            continue
        replacement = " ".join(words_in_body[:words]) + " ...\n\n"
        out[start:end] = list(replacement)
    return "".join(out)


def ask(
    host: str,
    model: str,
    prompt: str,
    system: str,
    *,
    num_predict: int,
    num_ctx: int | None = None,
    keep_alive: str = "",
    warm: bool = False,
) -> dict:
    options: dict[str, object] = {"temperature": 0.1, "num_predict": num_predict}
    if num_ctx:
        options["num_ctx"] = num_ctx
    body: dict[str, object] = {
        "model": model,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": prompt},
        ],
        "stream": False,
        "options": options,
    }
    if keep_alive:
        body["keep_alive"] = keep_alive
    payload = json.dumps(body).encode("utf-8")
    request = urllib.request.Request(
        f"{host}/api/chat", data=payload, headers={"Content-Type": "application/json"}
    )
    started = time.perf_counter()
    with urllib.request.urlopen(request, timeout=900) as response:
        result = json.loads(response.read().decode("utf-8"))
    wall_ms = (time.perf_counter() - started) * 1000
    return {
        "wall_ms": wall_ms,
        "prompt_tokens": result.get("prompt_eval_count", 0),
        "answer_tokens": result.get("eval_count", 0),
        "prefill_ms": result.get("prompt_eval_duration", 0) / 1_000_000,
        "gen_ms": result.get("eval_duration", 0) / 1_000_000,
    }


def main() -> int:
    settings = Settings.from_env()
    settings.llm_provider = "ollama"
    settings.llm_model = settings.llm_model or "gemma3:1b"

    index = IndexStore(settings).load()
    retriever = HybridRetriever(index, settings)
    assistant = build_assistant(settings, retriever, build_provider(settings))

    host = settings.ollama_host
    model = settings.llm_model

    print("warming the model so the first call is not a cold one...")
    ask(host, model, "hello", "", num_predict=1)

    cases = {
        "as shipped": dict(num_predict=900),
        "keep_alive 10m": dict(num_predict=900, keep_alive="10m"),
        "keep_alive + num_ctx 2048": dict(num_predict=900, keep_alive="10m", num_ctx=2048),
        "keep_alive + answer cap 320": dict(num_predict=320, keep_alive="10m"),
    }

    prompts = {}
    for question in QUESTIONS:
        prepared = assistant._prepare(question)
        prompts[question] = prepared.prompt

    results: dict[str, list[dict]] = {}

    for name, kwargs in cases.items():
        rows = []
        for question in QUESTIONS:
            row = ask(host, model, prompts[question], SYSTEM_PROMPT, **kwargs)
            row["question"] = question
            rows.append(row)
        results[name] = rows
        print(f"  {name}: mean {statistics.mean(r['wall_ms'] for r in rows):.0f} ms")

    print()
    for name, rows in results.items():
        def mean(key: str) -> float:
            return statistics.mean(row[key] for row in rows)

        print(f"  {name}")
        print(f"      prompt tokens  {mean('prompt_tokens'):>7.0f}")
        print(f"      prefill        {mean('prefill_ms'):>7.0f} ms")
        print(f"      answer tokens  {mean('answer_tokens'):>7.0f}")
        print(f"      generation     {mean('gen_ms'):>7.0f} ms")
        print(f"      mean wall      {mean('wall_ms'):>7.0f} ms")
        print(f"      worst wall     {max(r['wall_ms'] for r in rows):>7.0f} ms")
        print()

    # -- the trimmed sources, measured separately ------------------------
    print("trimmed sources (keep_alive 10m, answer cap 320)")
    for words in (200, 120, 80):
        rows = []
        for question in QUESTIONS:
            row = ask(
                host,
                model,
                trim_sources(prompts[question], words),
                SYSTEM_PROMPT,
                num_predict=320,
                keep_alive="10m",
            )
            rows.append(row)
        results[f"trimmed to {words} words"] = rows
        print(
            f"      {words:>4} words: prompt {statistics.mean(r['prompt_tokens'] for r in rows):>6.0f} tok"
            f"   mean {statistics.mean(r['wall_ms'] for r in rows):>7.0f} ms"
            f"   worst {max(r['wall_ms'] for r in rows):>7.0f} ms"
        )

    out = Path(__file__).resolve().parent / "speed_levers.json"
    out.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(f"\nwritten to {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
