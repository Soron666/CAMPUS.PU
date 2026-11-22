"""Why does the first request with a prompt cost so much more than the next?

The measurement that sent this script off: the same 1587-token prompt
took **25 seconds** the first time and **114 milliseconds** the second
time.  The generation time did not change at all.  So the cost is in
the *prefill* -- the model reading the prompt -- and it is paid once
per distinct prompt.

Three things could explain it, and they have different fixes:

* **the context window** -- Ollama reserves a key/value cache for the
  model's whole context length, and on a machine with no GPU that
  reservation is a large allocation of memory;
* **the prompt cache** -- Ollama keeps the key/value state of the last
  prompt, so a prompt that repeats is nearly free;
* **the machine** -- something else was running and the CPU was
  contended.

So the script varies ``num_ctx`` and the prompt, sends each prompt
twice, and reports the first and second cost separately.  If the first
cost falls with a smaller context window, the context window is the
lever.
"""

from __future__ import annotations

import json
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
    "What is the tuition fee for the BSc in CSE programme?",
    "Who is the chairman of the Department of Computer Science and Engineering?",
    "How many faculty members are there in the CSE department?",
]


def ask(host: str, model: str, prompt: str, *, num_ctx: int = 0,
        num_thread: int = 0, num_predict: int = 400) -> dict:
    options: dict[str, object] = {"temperature": 0.1, "num_predict": num_predict}
    if num_ctx:
        options["num_ctx"] = num_ctx
    if num_thread:
        options["num_thread"] = num_thread
    body = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "stream": False,
        "options": options,
        "keep_alive": "10m",
    }
    request = urllib.request.Request(
        f"{host}/api/chat",
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    started = time.perf_counter()
    with urllib.request.urlopen(request, timeout=900) as response:
        out = json.loads(response.read().decode("utf-8"))
    return {
        "wall_ms": (time.perf_counter() - started) * 1000,
        "prompt_tokens": out.get("prompt_eval_count", 0),
        "prefill_ms": out.get("prompt_eval_duration", 0) / 1e6,
        "load_ms": out.get("load_duration", 0) / 1e6,
        "gen_ms": out.get("eval_duration", 0) / 1e6,
        "answer_tokens": out.get("eval_count", 0),
    }


def main() -> int:
    settings = Settings.from_env()
    settings.llm_provider = "ollama"

    index = IndexStore(settings).load()
    retriever = HybridRetriever(index, settings)
    assistant = build_assistant(settings, retriever, build_provider(settings))

    prompts = []
    for question in QUESTIONS:
        prepared = assistant._prepare(question)
        prompts.append((question, prepared.prompt))

    print(f"model: {settings.llm_model}")
    print(f"prompt sizes: {[len(p) for _, p in prompts]} chars\n")

    for num_ctx in (0, 2048, 4096, 8192):
        label = "default" if not num_ctx else str(num_ctx)
        print(f"--- num_ctx = {label}")
        first_prefill = []
        second_prefill = []
        for question, prompt in prompts:
            one = ask(
                settings.ollama_host, settings.llm_model, prompt, num_ctx=num_ctx
            )
            two = ask(
                settings.ollama_host, settings.llm_model, prompt, num_ctx=num_ctx
            )
            first_prefill.append(one["prefill_ms"])
            second_prefill.append(two["prefill_ms"])
            print(
                f"   {question[:40]:<42} tok {one['prompt_tokens']:>5}  "
                f"first prefill {one['prefill_ms']:>8.0f} ms  "
                f"second {two['prefill_ms']:>7.0f} ms  "
                f"gen {one['gen_ms']:>7.0f} ms"
            )
        print(
            f"   mean first prefill {sum(first_prefill) / len(first_prefill):>8.0f} ms"
            f"   mean second {sum(second_prefill) / len(second_prefill):>7.0f} ms\n"
        )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
