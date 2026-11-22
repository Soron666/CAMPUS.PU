"""Is the echo-skip a net gain or a net loss for the fallback?

The extractive provider used to quote a sentence that merely restates the
question -- a FAQ heading, or the "question" line of a correction.  It
now skips such a sentence in favour of one that carries information.

That change and the corpus repair both landed together, so the
extractive baseline's numbers moved for two reasons at once.  This
script measures one of them: it re-runs the whole benchmark with the
echo check switched off, leaving everything else exactly as it is.

Run:
    python diagnostics/measure_echo_effect.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from campus_pu.config import Settings
from campus_pu.corpus.store import IndexStore
from campus_pu.eval.runner import run_benchmark
from campus_pu.grounding.answerer import build_assistant
from campus_pu.llm import provider as provider_module
from campus_pu.llm.provider import ExtractiveProvider
from campus_pu.retrieval.hybrid import HybridRetriever


def measure(settings, label: str) -> dict:
    index = IndexStore(settings).load()
    retriever = HybridRetriever(index, settings)
    assistant = build_assistant(settings, retriever, ExtractiveProvider())
    report = run_benchmark(assistant, settings, verbose=False, workers=1)
    m = report.metrics
    print(f"--- {label} ---")
    print(f"  answered       : {m.answerable_answered}/{m.answerable_total}")
    print(f"  recall         : {m.mean_keyword_recall:.4f}")
    print(f"  citation acc   : {m.mean_citation_accuracy:.4f}")
    print(f"  retrieval hit  : {m.retrieval_hit_rate:.4f}")
    print(f"  refused        : {m.correct_refusals}/{m.unanswerable_total}")
    return {
        "answered": m.answerable_answered,
        "recall": m.mean_keyword_recall,
        "citation": m.mean_citation_accuracy,
        "refused": m.correct_refusals,
        "results": {r.id: r for r in report.results},
    }


def main() -> int:
    settings = Settings.from_env()
    settings.llm_provider = "extractive"

    with_echo = measure(settings, "echo skipped (shipped)")

    original = provider_module._is_question_echo
    provider_module._is_question_echo = lambda sentence, query_tokens: False
    try:
        without_echo = measure(settings, "echo quoted (the old behaviour)")
    finally:
        provider_module._is_question_echo = original

    print()
    print("difference (old minus new)")
    print(f"  answered : {without_echo['answered'] - with_echo['answered']:+d}")
    print(f"  recall   : {without_echo['recall'] - with_echo['recall']:+.4f}")
    print(f"  refused  : {without_echo['refused'] - with_echo['refused']:+d}")

    quoted = [
        qid
        for qid, row in with_echo["results"].items()
        if "?" in str(row.answer_text) and row.answer_text.strip().endswith("?")
    ]
    if quoted:
        print()
        print(f"answers that are still just a question ({len(quoted)}):")
        for qid in quoted[:6]:
            row = with_echo["results"][qid]
            print(f"  {qid}: {' '.join(row.answer_text.split())[:110]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
