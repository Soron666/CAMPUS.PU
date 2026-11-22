"""Does the server reuse the part of the prompt that does not change?

The prompt is put together as **sources first**, then the question, then
the instructions.  The instructions are the same every time -- about
350 tokens of them -- but they sit *after* the part that changes, so
there is no shared prefix for the server to reuse: every question makes
the model read the whole prompt again.

Ollama keeps the key/value state of the last prompt.  If it reuses a
*common prefix* -- not only an identical prompt -- then moving the
fixed instructions to the front would make them free, and the prefill
would fall by the size of the instructions.

This script measures that directly:

    A   a prompt with a long fixed head and one tail
    B   the same fixed head, a different tail   <- shares a prefix with A
    C   a different fixed head, a different tail <- shares nothing

If B is much cheaper than C, the prefix is reused and the prompt can be
reordered for free.  If they are the same, it cannot, and the prompt
must stay as it is.
"""

from __future__ import annotations

import json
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from campus_pu.config import Settings  # noqa: E402

HEAD_A = "\n".join(f"Rule {i}: the assistant must never invent a fee, a date or a code." for i in range(180))
HEAD_B = "\n".join(f"Clause {i}: the department will publish the schedule for the evening batch." for i in range(180))
TAIL_A = "\n".join(f"Passage {i}: the laboratory session for CSE 322 is held every Tuesday." for i in range(120))
TAIL_B = "\n".join(f"Section {i}: the tuition fee for the BSc in CSE is 3000 taka per credit." for i in range(120))
TAIL_C = "\n".join(f"Clause {i}: the admission form must be submitted before the deadline." for i in range(120))


def ask(host: str, model: str, text: str) -> dict:
    body = {
        "model": model,
        "messages": [{"role": "user", "content": text}],
        "stream": False,
        "options": {"temperature": 0.1, "num_predict": 8},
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
    }


def main() -> int:
    settings = Settings.from_env()
    host = settings.ollama_host
    model = settings.llm_model

    print(f"model: {model}\n")

    steps = [
        ("A  first prompt with head A", HEAD_A + "\n" + TAIL_A),
        ("B  same head A, different tail", HEAD_A + "\n" + TAIL_B),
        ("C  different head, different tail", HEAD_B + "\n" + TAIL_C),
        ("D  head A again, different tail", HEAD_A + "\n" + TAIL_C),
        ("E  the first prompt, unchanged", HEAD_A + "\n" + TAIL_A),
    ]

    rows = []
    for label, text in steps:
        result = ask(host, model, text)
        rows.append((label, result))
        print(
            f"  {label:<36} tokens {result['prompt_tokens']:>5}  "
            f"prefill {result['prefill_ms']:>8.0f} ms  "
            f"wall {result['wall_ms']:>8.0f} ms"
        )

    b = rows[1][1]["prefill_ms"]
    c = rows[2][1]["prefill_ms"]
    e = rows[4][1]["prefill_ms"]
    print()
    if b < c * 0.7:
        print(
            f"  the shared prefix IS reused: {b:.0f} ms against {c:.0f} ms "
            f"for a prompt with nothing in common."
        )
        print("  Moving the fixed instructions to the front of the prompt pays.")
    else:
        print(
            f"  the shared prefix is NOT reused: {b:.0f} ms against {c:.0f} ms. "
            "Reordering the prompt would not help."
        )
    print(f"  (the same prompt sent again: {e:.0f} ms)")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())
