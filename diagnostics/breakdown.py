"""Where the seconds go on the shipped path."""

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
]


def main() -> int:
    settings = Settings.from_env()
    settings.llm_provider = "ollama"

    index = IndexStore(settings).load()
    retriever = HybridRetriever(index, settings)
    assistant = build_assistant(settings, retriever, build_provider(settings))

    for question in QUESTIONS:
        for _ in range(2):
            started = time.perf_counter()
            prepared = assistant._prepare(question)
            prepared_ms = (time.perf_counter() - started) * 1000

            body = {
                "model": settings.llm_model,
                "messages": [
                    {"role": "system", "content": "You are CAMPUS.PU."},
                    {"role": "user", "content": prepared.prompt},
                ],
                "stream": False,
                "options": {"temperature": 0.1, "num_predict": 400},
                "keep_alive": "10m",
            }
            request = urllib.request.Request(
                f"{settings.ollama_host}/api/chat",
                data=json.dumps(body).encode("utf-8"),
                headers={"Content-Type": "application/json"},
            )
            model_started = time.perf_counter()
            with urllib.request.urlopen(request, timeout=600) as response:
                out = json.loads(response.read().decode("utf-8"))
            model_ms = (time.perf_counter() - model_started) * 1000

            print(
                f"  prepare {prepared_ms:>8.0f} ms | prompt {len(prepared.prompt):>6} chars"
                f" | model wall {model_ms:>8.0f} ms"
                f" | prompt tok {out.get('prompt_eval_count', 0):>5}"
                f" | prefill {out.get('prompt_eval_duration', 0) / 1e6:>7.0f} ms"
                f" | gen {out.get('eval_duration', 0) / 1e6:>8.0f} ms"
                f" | answer tok {out.get('eval_count', 0):>4}"
            )
        print(f"  -- {question}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
