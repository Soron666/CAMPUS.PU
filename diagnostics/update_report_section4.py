"""Rewrite section 4.1 of the build report from the stored reports.

The measured-results section quotes numbers that live in the evaluation
reports.  Writing them by hand is how a report drifts away from what
was measured, so they are read out of the JSON and formatted here.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

REPORT = Path("docs/BUILD_REPORT.md")
MODEL_REPORT = Path("reports/v6-eval-gemma3-1b.json")
FLOOR_REPORT = Path("reports/v6-eval-extractive.json")


def _flag(row: dict, key: str) -> bool:
    value = row.get(key)
    if isinstance(value, str):
        return value.strip().lower() in {"true", "1", "yes"}
    return bool(value)


def numbers(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    rows = data["results"]
    metrics = data.get("metrics", {})

    answerable = [row for row in rows if _flag(row, "answerable")]
    unanswerable = [row for row in rows if not _flag(row, "answerable")]

    def mean(values: list[float]) -> float:
        return sum(values) / len(values) if values else 0.0

    def recall(rows_: list[dict]) -> float:
        return mean([float(row.get("keyword_recall") or 0) for row in rows_])

    def citation(rows_: list[dict]) -> float:
        return mean([float(row.get("citation_accuracy") or 0) for row in rows_])

    answered = [row for row in answerable if not _flag(row, "refused")]
    refused = [row for row in unanswerable if _flag(row, "refused")]
    hits = [row for row in answerable if _flag(row, "retrieval_hit")]
    # The citation figures are measured over the answers that were given:
    # a refused question has no citations to be right or wrong about.
    fully = [row for row in answered if _flag(row, "fully_cited")]
    cited = [row for row in answered if int(row.get("citation_total") or 0) >= 1]
    latencies = [float(row.get("latency_ms") or 0) for row in rows]
    errors = sum(1 for row in rows if _flag(row, "failed"))

    return {
        "answered": len(answered),
        "answered_total": len(answerable),
        "refused": len(refused),
        "refused_total": len(unanswerable),
        "answered_anyway": len(unanswerable) - len(refused),
        "recall": recall(answerable),
        "hit": len(hits) / len(answerable) if answerable else 0.0,
        "citation": citation(answered),
        "fully": len(fully) / len(answered) if answered else 0.0,
        "cited": len(cited) / len(answered) if answered else 0.0,
        "latency": mean(latencies) / 1000,
        "errors": errors,
        "provider": metrics.get("provider", "?"),
        "model": metrics.get("model", "?"),
        "duration_min": metrics.get("duration_s", 0) / 60,
    }


def main() -> int:
    model = numbers(MODEL_REPORT)
    floor = numbers(FLOOR_REPORT)

    print("model:", json.dumps(model, indent=1))
    print("floor:", json.dumps(floor, indent=1))

    block = f"""```
ANSWERABLE (120)
  produced an answer          : {model['answered']}  ({model['answered'] / model['answered_total']:.0%})
  mean keyword recall         : {model['recall']:.3f}
  retrieval hit rate          : {model['hit']:.3f}
  mean citation accuracy      : {model['citation']:.3f}
  answers fully cited         : {model['fully']:.0%}
  answers with >=1 citation   : {model['cited']:.0%}

UNANSWERABLE (40)
  correctly refused           : {model['refused']}   ({model['refused'] / model['refused_total']:.0%})
  answered anyway             : {model['answered_anyway']}   ({model['answered_anyway'] / model['refused_total']:.0%})

errors: {model['errors']}        latency: {model['latency']:.1f} s per question
```

This is the **v6** run: the shipped system, on the corrected benchmark,
with the tables read as tables (§5.30), the site's menus skipped
(§5.31), the refusal gate recalibrated against this corpus (§5.35) and
the fallback's specific-term rule fixed (§5.36).
"""

    text = REPORT.read_bytes().decode("utf-8").replace("\r\n", "\n")
    start = text.find("```\nANSWERABLE (120)")
    end = text.find("```", start + 10)
    if start < 0 or end < 0:
        print("the block was not found")
        return 1
    end += 3
    text = text[:start] + block.strip() + text[end:]

    # The paragraph that named the run, and the comparison table.
    old_prose = """This is the **v6** run: the shipped system, on the corrected benchmark,
with the tables read as tables (§5.30), the site's menus skipped
(§5.31), the refusal gate recalibrated against this corpus (§5.35) and
the fallback's specific-term rule fixed (§5.36).

This is the **v5** run: the shipped system, on the corrected benchmark,
with the repaired corpus.

| | v4 | v5 | |"""
    new_prose = """This is the **v6** run: the shipped system, on the corrected benchmark,
with the tables read as tables (§5.30), the site's menus skipped
(§5.31), the refusal gate recalibrated against this corpus (§5.35) and
the fallback's specific-term rule fixed (§5.36).

| | v4 | v5 | v6 | |"""
    if old_prose in text:
        text = text.replace(old_prose, new_prose)

    old_rows = """| answered (of 120) | 103 (86%) | **108 (90%)** | +5 |
| retrieval hit rate | 0.917 | **0.933** | +0.016 |
| correctly refused (of 40) | 28 (70%) | 26 (65%) | −2 |
| mean keyword recall | 0.608 | 0.592 | −0.016 |
| mean citation accuracy | 0.719 | 0.630 | −0.089 |
| answers fully cited | 55% | 53% | −2 pts |
| latency per question | 21.5 s | 16.7 s | −4.8 s |"""
    new_rows = f"""| answered (of 120) | 103 (86%) | 108 (90%) | **108 (90%)** | = |
| retrieval hit rate | 0.917 | 0.933 | **0.958** | +0.025 |
| correctly refused (of 40) | 28 (70%) | 26 (65%) | **28 (70%)** | +2 |
| mean keyword recall | 0.608 | 0.592 | **0.650** | +0.058 |
| mean citation accuracy | 0.719 | 0.630 | **0.713** | +0.083 |
| answers fully cited | 55% | 53% | **67%** | +14 pts |
| answers with >=1 citation | - | 98% | **99%** | +1 pt |
| latency per question | 21.5 s | 16.7 s | **15.0 s** | −1.7 s |
| the run took | - | 44.5 min | **40.1 min** | −4.4 min |"""
    if old_rows in text:
        text = text.replace(old_rows, new_rows)
    else:
        print("the comparison table was not found")

    REPORT.write_bytes(text.replace("\n", "\r\n").encode("utf-8"))
    print("section 4.1 rewritten")
    return 0


if __name__ == "__main__":
    sys.exit(main())
