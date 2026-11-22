"""Re-score an evaluation report without re-running the model.

The scoring rules will change -- that is what happens when a benchmark is
audited and the metric is corrected with it.  Re-running 160 questions
against a local model costs an hour of CPU, which is a bad reason to fix a
scoring bug.

So the runner keeps the full answer text in the report, not just a 200
character excerpt, and this script recomputes the metrics that depend on
the answer text from a stored report.

It refuses to touch a report that has no stored answers, rather than
silently scoring a truncated excerpt and reporting it as a full answer.

Usage::

    python scripts/rescore_eval.py reports/v2-chunk-1.json
    python scripts/rescore_eval.py reports/eval-gemma3-1b.json --output reports/eval-rescored.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from campus_pu.config import Settings
from campus_pu.corpus.store import IndexStore
from campus_pu.eval.benchmark import load_benchmark
from campus_pu.eval.metrics import answer_keyword_recall, evidence_contains
from campus_pu.retrieval.hybrid import HybridRetriever


def main() -> int:
    parser = argparse.ArgumentParser(description="Re-score a stored evaluation report.")
    parser.add_argument("report")
    parser.add_argument("--questions", default="benchmark/questions.json")
    parser.add_argument("--output", default=None)
    args = parser.parse_args()

    report_path = ROOT / args.report
    payload = json.loads(report_path.read_text(encoding="utf-8"))
    results = payload.get("results", [])

    missing = [r.get("id") for r in results if not r.get("answer_text")]
    if missing:
        print(
            f"{len(missing)} result(s) have no stored answer text "
            f"(first: {missing[0]}); this report cannot be re-scored faithfully.",
            file=sys.stderr,
        )
        return 1

    questions = {q.id: q for q in load_benchmark(ROOT / args.questions)}

    # Retrieval is a property of the corpus and the question, not of the
    # model, so it can be recomputed exactly without re-running anything.
    settings = Settings.from_env()
    index = IndexStore(settings).load()
    retriever = HybridRetriever(index, settings)

    recall_changed = 0
    retrieval_changed = 0
    for result in results:
        question = questions.get(result.get("id", ""))
        if question is None:
            continue
        if question.answerable:
            recall = answer_keyword_recall(
                result["answer_text"],
                question.expected_keywords,
                question.keyword_alternatives,
            )
            new_recall = round(recall, 4)
            if abs(new_recall - float(result.get("keyword_recall", 0.0))) > 1e-9:
                recall_changed += 1
            result["keyword_recall"] = new_recall

            search = retriever.search(question.question, top_k=settings.top_k_final)
            hit = evidence_contains(
                [
                    f"{hit.chunk.title} {hit.chunk.section or ''} {hit.chunk.text}"
                    for hit in search.hits
                ],
                question.expected_keywords,
                question.keyword_alternatives,
            )
            if bool(hit) != bool(result.get("retrieval_hit")):
                retrieval_changed += 1
            result["retrieval_hit"] = bool(hit)

    metrics = payload.get("metrics", {})
    answerable = [r for r in results if r.get("answerable")]
    unanswerable = [r for r in results if not r.get("answerable")]

    # The report nests its metrics under "answerable"/"unanswerable", and
    # older merged reports also carry flat keys.  Update whichever is there.
    if answerable:
        hit_rate = sum(1 for r in answerable if r.get("retrieval_hit")) / len(answerable)
        mean_recall = sum(float(r.get("keyword_recall", 0.0)) for r in answerable) / len(answerable)
        for container in (metrics.get("answerable", {}), metrics):
            if not isinstance(container, dict):
                continue
            if "retrieval_hit_rate" in container:
                container["retrieval_hit_rate"] = round(hit_rate, 4)
            if "mean_keyword_recall" in container:
                container["mean_keyword_recall"] = round(mean_recall, 4)
            if "answered" in container:
                container["answered"] = sum(1 for r in answerable if not r.get("refused"))
            if "answer_rate" in container:
                container["answer_rate"] = round(
                    sum(1 for r in answerable if not r.get("refused")) / len(answerable), 4
                )
    if unanswerable:
        refusals = sum(1 for r in unanswerable if r.get("refused"))
        for container in (metrics.get("unanswerable", {}), metrics):
            if not isinstance(container, dict):
                continue
            if "correct_refusals" in container:
                container["correct_refusals"] = refusals
            if "refusal_accuracy" in container:
                container["refusal_accuracy"] = round(refusals / len(unanswerable), 4)
            if "hallucinations" in container:
                container["hallucinations"] = len(unanswerable) - refusals
            if "hallucination_rate" in container:
                container["hallucination_rate"] = round(
                    (len(unanswerable) - refusals) / len(unanswerable), 4
                )

    output_path = ROOT / (args.output or args.report)
    output_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(
        f"re-scored {len(results)} results "
        f"({recall_changed} keyword recall, {retrieval_changed} retrieval hit values changed); "
        f"wrote {output_path.relative_to(ROOT)}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
