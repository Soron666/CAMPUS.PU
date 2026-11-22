"""Where does a refusal come from -- the gate, or the model?

There are two ways this system says "I could not find that":

* the **gate** refuses before the model is called, because the retrieved
  passages do not support an answer; and
* the **model** reads the passages and declines.

They are different failures and they need different fixes.  A gate that
is too permissive shows up as false answers to questions the corpus does
not cover; a model that declines too readily shows up as questions the
corpus does cover going unanswered.

This prints the two populations side by side, with the gate's three
measurements for each question, so the threshold can be set from the
distribution rather than from a guess.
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


def _flag(row: dict, key: str) -> bool:
    value = row.get(key)
    if isinstance(value, str):
        return value.strip().lower() in {"true", "1", "yes"}
    return bool(value)


def main() -> int:
    report = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("reports/v6-eval-gemma3-1b.json")
    data = json.loads(report.read_text(encoding="utf-8"))
    rows = data["results"]

    settings = Settings()
    store = IndexStore(settings)
    index = store.load()
    retriever = HybridRetriever(index, settings)

    answerable = [row for row in rows if _flag(row, "answerable")]
    unanswerable = [row for row in rows if not _flag(row, "answerable")]

    print(f"thresholds: refuse_threshold={settings.refuse_threshold}, "
          f"refuse_min_lexical={settings.refuse_min_lexical}, "
          f"refuse_min_coverage={settings.refuse_min_coverage}")
    print()

    for label, population in (("ANSWERABLE", answerable), ("UNANSWERABLE", unanswerable)):
        print(f"== {label}: {len(population)} questions")
        refused = [row for row in population if _flag(row, "refused")]
        gate = [row for row in refused if "threshold" in (row.get("refusal_reason") or "")
                or "do not cover" in (row.get("refusal_reason") or "")
                or "key terms" in (row.get("refusal_reason") or "")]
        model = [row for row in refused if row not in gate]
        print(f"   refused {len(refused)}  (gate {len(gate)}, model {len(model)})")
        print()

    print("-- the three gate measurements, per question --")
    print(f"{'id':6} {'A':2} {'conf':>6} {'lex':>6} {'cov':>6}  refused by")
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
        reason = (row.get("refusal_reason") or "")[:28]
        who = "model" if reason.startswith("the model") else ("gate" if reason else "-")
        print(
            f"{row['id']:6} {'A' if _flag(row, 'answerable') else 'U':2} "
            f"{result.confidence:6.3f} {result.lexical_confidence:6.3f} {ratio:6.3f}  "
            f"{who}  {reason}"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
