"""Summarise an evaluation report as Markdown.

    python scripts/summarise_eval.py reports/eval-extractive.json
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


def main(argv: list[str]) -> int:
    if not argv:
        print("usage: summarise_eval.py <report.json>")
        return 2

    path = Path(argv[0])
    payload = json.loads(path.read_text(encoding="utf-8"))

    metrics = payload["metrics"]
    answerable = metrics["answerable"]
    unanswerable = metrics["unanswerable"]
    timing = metrics["timing"]
    results = payload.get("results", [])

    print(f"# Evaluation summary -- {path.name}\n")
    print(f"- provider: `{payload.get('provider')}` / `{payload.get('model') or '-'}`")
    print(f"- run at: {payload.get('started_at')}")
    print(f"- duration: {payload.get('duration_s')} s")
    corpus = payload.get("corpus") or {}
    if corpus:
        print(
            f"- corpus: {corpus.get('documents')} documents, "
            f"{corpus.get('chunks')} chunks, "
            f"{corpus.get('embedding_backend')} "
            f"(`{corpus.get('embedding_model')}`)"
        )
    print()

    print("| metric | value |")
    print("| --- | --- |")
    print(f"| answerable questions | {answerable['total']} |")
    print(f"| answered | {answerable['answered']} ({answerable['answer_rate']:.0%}) |")
    print(f"| mean keyword recall | {answerable['mean_keyword_recall']:.3f} |")
    print(f"| retrieval hit rate | {answerable['retrieval_hit_rate']:.3f} |")
    print(f"| mean citation accuracy | {answerable['mean_citation_accuracy']:.3f} |")
    print(f"| fully cited | {answerable['fully_cited_rate']:.0%} |")
    print(f"| with at least one citation | {answerable['cited_answer_rate']:.0%} |")
    print(f"| unanswerable questions | {unanswerable['total']} |")
    print(f"| correctly refused | {unanswerable['correct_refusals']} "
          f"({unanswerable['refusal_accuracy']:.0%}) |")
    print(f"| answered anyway | {unanswerable['hallucinations']} "
          f"({unanswerable['hallucination_rate']:.0%}) |")
    print(f"| mean latency | {timing['mean_latency_ms']:.0f} ms |")
    print()

    by_category: dict[str, list[dict]] = {}
    for result in results:
        by_category.setdefault(result["category"], []).append(result)

    print("## By category\n")
    print("| category | n | answer rate | mean recall | mean citation acc | refusal rate |")
    print("| --- | --- | --- | --- | --- | --- |")
    for category, rows in sorted(by_category.items()):
        answerable_rows = [r for r in rows if r["answerable"]]
        unanswerable_rows = [r for r in rows if not r["answerable"]]
        answered = sum(1 for r in answerable_rows if not r["refused"])
        recall = (
            sum(r["keyword_recall"] for r in answerable_rows) / len(answerable_rows)
            if answerable_rows else 0.0
        )
        citation = (
            sum(r["citation_accuracy"] for r in answerable_rows) / len(answerable_rows)
            if answerable_rows else 0.0
        )
        refused = sum(1 for r in unanswerable_rows if r["refused"])
        answer_rate = f"{answered / len(answerable_rows):.0%}" if answerable_rows else "-"
        refusal_rate = f"{refused / len(unanswerable_rows):.0%}" if unanswerable_rows else "-"
        print(
            f"| {category} | {len(rows)} | {answer_rate} | {recall:.3f} | "
            f"{citation:.3f} | {refusal_rate} |"
        )
    print()

    defects = payload.get("benchmark_defects") or []
    if defects:
        print("## Benchmark defects\n")
        for defect in defects:
            print(f"- {defect}")
        print()

    misses = payload.get("misses") or []
    print(f"## Misses ({len(misses)})\n")
    print("| id | question | why |")
    print("| --- | --- | --- |")
    for miss in misses:
        if miss["refused"]:
            why = "refused"
        else:
            why = f"recall {miss['keyword_recall']:.2f}, cite {miss['citation_accuracy']:.2f}"
        print(f"| {miss['id']} | {miss['question'][:70]} | {why} |")
    print()

    categories = Counter(r["category"] for r in results)
    print("## Composition\n")
    print(f"- categories: {dict(categories)}")
    print(f"- total questions: {len(results)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
