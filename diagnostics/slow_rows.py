"""Why was one question slow enough to distort the whole run?"""

from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

REPORTS = Path(__file__).resolve().parents[1] / "reports"


def show(name: str) -> None:
    data = json.loads((REPORTS / name).read_text(encoding="utf-8"))
    rows = data["results"]
    latencies = [r.get("latency_ms") or 0 for r in rows]
    clean = sorted(x for x in latencies if x)
    print(f"\n=== {name}")
    print(
        f"  mean {statistics.mean(clean) / 1000:.1f} s   "
        f"median {statistics.median(clean) / 1000:.1f} s   "
        f"max {max(clean) / 1000:.1f} s"
    )
    for row in sorted(rows, key=lambda r: -(r.get("latency_ms") or 0))[:6]:
        print(
            f"  {row['id']}  {int(row.get('latency_ms') or 0) / 1000:8.1f} s"
            f"  failed={row.get('failed')}"
            f"  refused={row.get('refused')}"
            f"  error={str(row.get('error'))[:70]}"
        )
        print(f"      Q: {row['question'][:88]}")
        print(f"      A: {(row.get('answer_text') or '')[:150]}")


for report in ("v8-eval-gemma3-1b.json", "v9-eval-gemma3-1b.json"):
    show(report)
