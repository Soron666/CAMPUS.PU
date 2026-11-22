"""Compare two evaluation reports, question by question.

The headline numbers move between runs for two very different reasons,
and the difference matters:

* the **deterministic** half -- retrieval hit rate, answer rate, refusal
  rate -- depends on the corpus and the gate, not on the sampler, so a
  change in those is a real effect and can be attributed;
* the **generated** half -- keyword recall, citation accuracy -- depends
  on a sample from a model that is not deterministic, so a change is
  only meaningful if it is bigger than the run-to-run band.

This script measures both: how many questions moved, and by how much.

Run:
    python diagnostics/compare_evals.py reports/v4-eval-gemma3-1b.json reports/v5-eval-gemma3-1b.json
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def load(path: str) -> dict:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return {r["id"]: r for r in data.get("results", [])}, data


def main() -> int:
    if len(sys.argv) < 3:
        print(__doc__)
        return 1

    old, old_data = load(sys.argv[1])
    new, new_data = load(sys.argv[2])

    print(f"before: {sys.argv[1]}")
    print(f"after : {sys.argv[2]}")
    print()

    shared = [qid for qid in new if qid in old]
    print(f"questions compared : {len(shared)}")
    print()

    print("DETERMINISTIC METRICS (a change here is a real effect)")
    print("-" * 68)
    for label, key in (
        ("answered", lambda r: not r.get("refused") and not r.get("failed")),
        ("refused", lambda r: bool(r.get("refused"))),
        ("retrieval hit", lambda r: bool(r.get("retrieval_hit"))),
    ):
        before = sum(1 for qid in shared if key(old[qid]))
        after = sum(1 for qid in shared if key(new[qid]))
        moved = sum(1 for qid in shared if key(old[qid]) != key(new[qid]))
        print(f"  {label:16}: {before:3d} -> {after:3d}   ({after - before:+d})   moved on {moved}")

    print()
    print("SAMPLED METRICS (a change here is inside the noise band)")
    print("-" * 68)
    for label, key in (
        ("keyword recall", lambda r: float(r.get("keyword_recall", 0.0))),
        ("citation accuracy", lambda r: float(r.get("citation_accuracy", 0.0))),
    ):
        before = sum(key(old[qid]) for qid in shared) / max(1, len(shared))
        after = sum(key(new[qid]) for qid in shared) / max(1, len(shared))
        deltas = [key(new[qid]) - key(old[qid]) for qid in shared]
        moved = [d for d in deltas if abs(d) > 1e-9]
        mean_abs = sum(abs(d) for d in deltas) / max(1, len(deltas))
        print(
            f"  {label:20}: {before:.4f} -> {after:.4f}  ({after - before:+.4f})   "
            f"moved on {len(moved)}/{len(shared)} ({len(moved) / max(1, len(shared)):.0%}), "
            f"mean |delta| {mean_abs:.3f}"
        )

    print()
    print("ONE QUESTION ON THE MEAN")
    print("-" * 68)
    print(f"  one question out of {len(shared)} moves the mean by {1 / max(1, len(shared)):.4f}")

    print()
    print("LARGEST MOVES")
    print("-" * 68)
    rows = []
    for qid in shared:
        d = float(new[qid].get("citation_accuracy", 0.0)) - float(old[qid].get("citation_accuracy", 0.0))
        if abs(d) > 0.4:
            rows.append((d, qid, new[qid].get("question", "")[:70]))
    rows.sort()
    for d, qid, question in rows[:8]:
        print(f"  {qid:6} {d:+.2f}  {question}")
    if len(rows) > 8:
        print(f"  ... and {len(rows) - 8} more with a move over 0.40")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
