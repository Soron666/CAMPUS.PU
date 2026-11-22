"""Merge chunked evaluation reports into one.

A local model on a CPU takes tens of seconds per question, so the
160-question set does not fit in one run.  This merges the slices back
together and recomputes the aggregate metrics over all of them, so the
merged report is a real evaluation of the whole set and not an average
of averages.

    python scripts/merge_evals.py reports/chunk-*.json reports/eval-merged.json
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

# The default Windows console is cp1252 and cannot represent Bangla,
# which the benchmark contains.  Reconfigure once, here, rather than
# sprinkling errors="ignore" through the code.
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except (AttributeError, ValueError):
    pass

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from campus_pu.eval.metrics import Metrics  # noqa: E402


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print("usage: merge_evals.py <out.json> <chunk1.json> [chunk2.json ...]")
        return 2

    output = Path(argv[0])
    chunks = [Path(p) for p in argv[1:]]

    results: list[dict] = []
    seen: set[str] = set()
    provider = ""
    model = ""
    corpus: dict = {}
    defects: list[str] = []
    started = ""
    total_duration = 0.0

    for chunk in chunks:
        payload = json.loads(chunk.read_text(encoding="utf-8"))
        provider = payload.get("provider", provider) or provider
        model = payload.get("model", model) or model
        corpus = payload.get("corpus") or corpus
        started = started or payload.get("started_at", "")
        total_duration += float(payload.get("duration_s", 0.0))
        defects.extend(payload.get("benchmark_defects") or [])
        for result in payload.get("results", []):
            if result["id"] in seen:
                continue
            seen.add(result["id"])
            results.append(result)

    metrics = Metrics()
    misses: list[dict] = []

    for result in results:
        metrics.total_ms += float(result.get("latency_ms", 0.0))
        if result.get("failed"):
            metrics.errors += 1
            metrics.error_ids.append(result["id"])
            continue
        if result["answerable"]:
            metrics.answerable_total += 1
            if not result["refused"]:
                metrics.answerable_answered += 1
                metrics.keyword_recall_sum += float(result["keyword_recall"])
                metrics.citation_accuracy_sum += float(result["citation_accuracy"])
                if result["fully_cited"]:
                    metrics.fully_cited += 1
                if result["citation_total"]:
                    metrics.answered_with_citation += 1
            if result["retrieval_hit"]:
                metrics.retrieval_hits += 1
            if (
                result["refused"]
                or float(result["keyword_recall"]) < 0.5
                or float(result["citation_accuracy"]) < 0.5
            ):
                misses.append(result)
        else:
            metrics.unanswerable_total += 1
            if result["refused"]:
                metrics.correct_refusals += 1
            else:
                metrics.hallucinations += 1
                misses.append(result)
    merged = {
        "provider": provider,
        "model": model,
        "started_at": started,
        "duration_s": round(total_duration, 2),
        "corpus": corpus,
        "merged_from": [str(p) for p in chunks],
        "metrics": metrics.to_dict(),
        "benchmark_defects": defects,
        "misses": misses,
        "results": results,
    }

    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(merged, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"merged {len(results)} questions from {len(chunks)} chunks -> {output}")
    print(f"  answerable   : {metrics.answerable_total}")
    print(f"  unanswerable : {metrics.unanswerable_total}")
    print(f"  duration     : {total_duration / 60:.1f} min")
    print(f"  languages    : {dict(Counter(r['category'] for r in results))}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
