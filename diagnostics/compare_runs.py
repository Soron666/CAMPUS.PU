"""Compare three runs: what changed, and what it cost."""

from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

REPORTS = Path(__file__).resolve().parents[1] / "reports"

RUNS = [
    ("v9  five passages", "v9-eval-gemma3-1b.json"),
    ("v10 four passages", "v10-eval-gemma3-1b.json"),
    ("v11 four passages, final index", "v11-eval-gemma3-1b.json"),
]


def main() -> int:
    for label, name in RUNS:
        path = REPORTS / name
        if not path.exists():
            print(f"{label}: {name} is missing")
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        rows = data["results"]
        lat = [r.get("latency_ms") or 0 for r in rows]
        lat = sorted(x for x in lat if x)
        answered = [r for r in rows if not r.get("refused") and not r.get("failed")]
        words = [len((r.get("answer_text") or "").split()) for r in answered]
        citations = [r.get("citation_total") or 0 for r in answered]
        print(f"\n=== {label}")
        print(
            f"  latency   mean {statistics.mean(lat) / 1000:6.1f} s   "
            f"median {statistics.median(lat) / 1000:6.1f} s   "
            f"p90 {lat[int(len(lat) * 0.9)] / 1000:6.1f} s   "
            f"worst {max(lat) / 1000:6.1f} s"
        )
        print(
            f"  answers   {len(answered)} answered   "
            f"mean {statistics.mean(words):5.1f} words   "
            f"mean {statistics.mean(citations):4.1f} citations"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
