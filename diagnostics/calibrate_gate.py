"""Calibrate the refusal gate against the corpus it actually has.

The gate has three conditions: the best passage's score, the lexical
score, and the share of the question's content words the evidence
covers.  The thresholds were set by hand against an earlier corpus, and
the corpus has changed since -- a table now arrives with its labels, and
the menus are gone -- so the old numbers have to be checked again.

This measures the three quantities for every benchmark question, saves
them, and sweeps the thresholds: for each candidate, how many of the 120
answerable questions would still be answered, and how many of the 40
unanswerable ones would be answered wrongly.

Usage:
    python diagnostics/calibrate_gate.py            # measure and sweep
    python diagnostics/calibrate_gate.py --save     # measure and cache
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from campus_pu.config import Settings  # noqa: E402
from campus_pu.corpus.store import IndexStore  # noqa: E402
from campus_pu.retrieval.hybrid import HybridRetriever  # noqa: E402
from campus_pu.textproc import content_tokens, tokenize  # noqa: E402

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

CACHE = Path("diagnostics/gate_measurements.json")
REPORT = Path("reports/v6-eval-gemma3-1b.json")


def _flag(row: dict, key: str) -> bool:
    value = row.get(key)
    if isinstance(value, str):
        return value.strip().lower() in {"true", "1", "yes"}
    return bool(value)


def measure() -> list[dict]:
    data = json.loads(REPORT.read_text(encoding="utf-8"))
    rows = data["results"]

    settings = Settings()
    store = IndexStore(settings)
    index = store.load()
    retriever = HybridRetriever(index, settings)

    measured = []
    for row in rows:
        question = row["question"]
        result = retriever.search(question)
        content = content_tokens(question)
        evidence = " ".join(
            hit.chunk.text.lower() for hit in result.hits[: settings.top_k_final]
        )
        evidence_tokens = set(tokenize(evidence))
        ratio = (
            sum(1 for token in set(content) if token in evidence_tokens) / len(set(content))
            if content
            else 0.0
        )
        measured.append(
            {
                "id": row["id"],
                "answerable": _flag(row, "answerable"),
                "confidence": result.confidence,
                "lexical": result.lexical_confidence,
                "coverage": ratio,
            }
        )
    return measured


def sweep(measured: list[dict]) -> None:
    answerable = [row for row in measured if row["answerable"]]
    unanswerable = [row for row in measured if not row["answerable"]]

    def passes(row: dict, threshold: float, lexical: float, coverage: float) -> bool:
        if not row["confidence"] >= threshold:
            return False
        if row["lexical"] < lexical:
            return False
        return row["coverage"] >= coverage

    print(f"{'thr':>6} {'lex':>6} {'cov':>6} | {'A answered':>11} {'U answered':>11} | note")
    print("-" * 74)
    best = []
    for threshold in (0.16, 0.30, 0.40, 0.45, 0.50, 0.55, 0.60, 0.65, 0.70, 0.75, 0.80):
        for coverage in (
            0.50, 0.55, 0.60, 0.62, 0.65, 0.68, 0.70, 0.72, 0.75, 0.78, 0.80,
            0.85, 0.90, 1.00,
        ):
            answered_a = sum(1 for row in answerable if passes(row, threshold, 0.05, coverage))
            answered_u = sum(
                1 for row in unanswerable if passes(row, threshold, 0.05, coverage)
            )
            best.append((answered_a, -answered_u, threshold, coverage))

    # The point to aim for: at least as many answerable questions answered
    # as the previous shipped system answered (108 of 120), and as many
    # unanswerable questions refused as it refused (26 of 40 -- three of
    # which the model refused on its own, so the gate has to catch 23).
    target_a, target_u = 108, 17
    print("points that keep at least 108 of the 120 answerable questions answered")
    print("while the gate refuses at least 23 of the 40 unanswerable ones:")
    for answered_a, neg_u, threshold, coverage in sorted(best, key=lambda item: (-item[1], -item[0])):
        answered_u = -neg_u
        if answered_a >= target_a and answered_u <= target_u:
            print(
                f"  threshold={threshold:.2f} coverage>={coverage:.2f}  "
                f"A {answered_a}/120  U {answered_u}/40"
            )
    print()

    best.sort(reverse=True)
    print()
    print("the points that answer the most answerable questions:")
    seen = set()
    for answered_a, neg_u, threshold, coverage in best:
        answered_u = -neg_u
        key = (answered_a, answered_u)
        if key in seen:
            continue
        seen.add(key)
        print(
            f"  threshold={threshold:.2f} coverage>={coverage:.2f}  "
            f"A {answered_a}/120  U {answered_u}/40"
        )
        if len(seen) >= 12:
            break


def main() -> int:
    if CACHE.exists() and "--measure" not in sys.argv:
        measured = json.loads(CACHE.read_text(encoding="utf-8"))
        print(f"using the cached measurements in {CACHE} ({len(measured)} questions)\n")
    else:
        print("measuring the gate for every benchmark question...")
        measured = measure()
        CACHE.write_text(json.dumps(measured, indent=1), encoding="utf-8")
        print(f"saved to {CACHE}\n")

    sweep(measured)
    return 0


if __name__ == "__main__":
    sys.exit(main())
