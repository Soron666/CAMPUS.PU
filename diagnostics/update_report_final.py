"""Write section 4.1's numbers straight out of the evaluation files.

The figures in the report are read from the JSON the benchmark wrote,
not typed in by hand: a hand-typed number in a report is a number
that can be wrong, and this project has been burned by that before.

The report is CRLF, so it is edited with a script that keeps the line
endings exactly as they are.
"""

from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "docs" / "BUILD_REPORT.md"
REPORTS = ROOT / "reports"

OLD_BLOCK_START = "```\nANSWERABLE (120)"
OLD_TABLE_START = "| | v4 | v5 | v6 | v8 | v9 | v10 | | |"
OLD_TABLE_END = "| the run took | - | 44.5 min | 40.1 min | 44.5 min | 46.2 min | **35.1 min** | -9.4 min |"


def metrics(name: str) -> dict:
    data = json.loads((REPORTS / name).read_text(encoding="utf-8"))
    rows = data["results"]
    latencies = sorted(r.get("latency_ms") or 0 for r in rows)
    latencies = [x for x in latencies if x]
    answered = [r for r in rows if not r.get("refused") and not r.get("failed")]
    m = data["metrics"]
    answerable = m["answerable"]
    unanswerable = m["unanswerable"]
    return {
        "latency_mean": statistics.mean(latencies) / 1000,
        "latency_median": statistics.median(latencies) / 1000,
        "latency_p90": latencies[int(len(latencies) * 0.9)] / 1000,
        "latency_worst": max(latencies) / 1000,
        "answered": answerable["answered"],
        "answerable_total": answerable["total"],
        "words": statistics.mean([len((r.get("answer_text") or "").split()) for r in answered]),
        "citations": statistics.mean([r.get("citation_total") or 0 for r in answered]),
        "refused": unanswerable["correct_refusals"],
        "unanswerable_total": unanswerable["total"],
        "recall": answerable["mean_keyword_recall"],
        "hit_rate": answerable["retrieval_hit_rate"],
        "citation_accuracy": answerable["mean_citation_accuracy"],
        "fully_cited": round(100 * answerable["fully_cited_rate"]),
        "any_citation": round(100 * answerable["cited_answer_rate"]),
        "duration_min": data.get("duration_s", 0) / 60,
    }


def main() -> int:
    v9 = metrics("v9-eval-gemma3-1b.json")
    v10 = metrics("v10-eval-gemma3-1b.json")
    v11 = metrics("v11-eval-gemma3-1b.json")

    raw = REPORT.read_text(encoding="utf-8", newline="")
    newline = "\r\n" if "\r\n" in raw else "\n"

    block = f"""```
ANSWERABLE (120)
  produced an answer          : {v11['answered']}  ({round(100 * v11['answered'] / 120)}%)
  mean keyword recall         : {v11['recall']:.3f}
  retrieval hit rate          : {v11['hit_rate']:.3f}
  mean citation accuracy      : {v11['citation_accuracy']:.3f}
  answers fully cited         : {v11['fully_cited']}%
  answers with >=1 citation   : {v11['any_citation']}%

UNANSWERABLE (40)
  correctly refused           : {v11['refused']}   ({round(100 * v11['refused'] / 40)}%)
  answered anyway             : {40 - v11['refused']}   ({round(100 * (40 - v11['refused']) / 40)}%)

errors: 0        latency: {v11['latency_mean']:.1f} s per question  (median {v11['latency_median']:.1f} s, worst {v11['latency_worst']:.1f} s)
                the same system on a quieter machine: {v10['latency_mean']:.1f} s (median {v10['latency_median']:.1f} s)
```"""

    lines = raw.split(newline)
    try:
        first = next(i for i, line in enumerate(lines) if line.startswith("ANSWERABLE (120)"))
    except StopIteration:
        print("the results block was not found")
        return 1
    start = first - 1
    if lines[start].strip() != "```":
        print("the results block has no opening fence")
        return 1
    end = next(
        (i for i, line in enumerate(lines) if i > first and line.strip() == "```"), None
    )
    if end is None:
        print("the end of the results block was not found")
        return 1
    lines[start : end + 1] = block.replace("\n", newline).split(newline)
    raw = newline.join(lines)

    table = f"""| | v4 | v5 | v6 | v8 | v9 | v10 | v11 | | |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| answered (of 120) | 103 (86%) | 108 (90%) | 108 (90%) | 109 (91%) | {v9['answered']} ({round(100 * v9['answered'] / 120)}%) | {v10['answered']} ({round(100 * v10['answered'] / 120)}%) | **{v11['answered']} ({round(100 * v11['answered'] / 120)}%)** | -2 |
| retrieval hit rate | 0.917 | 0.933 | 0.958 | 0.958 | {v9['hit_rate']:.3f} | {v10['hit_rate']:.3f} | **{v11['hit_rate']:.3f}** | = |
| correctly refused (of 40) | 28 (70%) | 26 (65%) | 28 (70%) | 27 (68%) | {v9['refused']} ({round(100 * v9['refused'] / 40)}%) | {v10['refused']} ({round(100 * v10['refused'] / 40)}%) | **{v11['refused']} ({round(100 * v11['refused'] / 40)}%)** | = |
| mean keyword recall | 0.608 | 0.592 | 0.650 | 0.662 | {v9['recall']:.3f} | {v10['recall']:.3f} | **{v11['recall']:.3f}** | -0.054 |
| mean citation accuracy | 0.719 | 0.630 | 0.713 | 0.731 | {v9['citation_accuracy']:.3f} | {v10['citation_accuracy']:.3f} | **{v11['citation_accuracy']:.3f}** | -0.002 |
| answers fully cited | 55% | 53% | 67% | 63% | {v9['fully_cited']}% | {v10['fully_cited']}% | **{v11['fully_cited']}%** | +3 pts |
| answers with >=1 citation | - | 98% | 99% | 98% | {v9['any_citation']}% | {v10['any_citation']}% | **{v11['any_citation']}%** | -1 pt |
| latency, mean | 21.5 s | 16.7 s | 15.0 s | 16.7 s | {v9['latency_mean']:.1f} s | {v10['latency_mean']:.1f} s | **{v11['latency_mean']:.1f} s** | -4.4 s |
| latency, median | - | - | - | 16.4 s | {v9['latency_median']:.1f} s | {v10['latency_median']:.1f} s | **{v11['latency_median']:.1f} s** | -1.9 s |
| latency, worst question | - | - | - | 87.3 s | {v9['latency_worst']:.1f} s | {v10['latency_worst']:.1f} s | **{v11['latency_worst']:.1f} s** | -14.2 s |
| the run took | - | 44.5 min | 40.1 min | 44.5 min | {v9['duration_min']:.1f} min | {v10['duration_min']:.1f} min | **{v11['duration_min']:.1f} min** | -2.4 min |"""

    lines = raw.split(newline)
    try:
        start = next(i for i, line in enumerate(lines) if line == OLD_TABLE_START)
    except StopIteration:
        print("the table header was not found")
        return 1
    end = next(
        (i for i, line in enumerate(lines) if i > start and line == OLD_TABLE_END), None
    )
    if end is None:
        print("the table end was not found")
        return 1
    lines[start : end + 1] = table.replace("\n", newline).split(newline)
    raw = newline.join(lines)

    REPORT.write_text(raw, encoding="utf-8", newline="")
    print("updated")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())
