"""Show one question side by side in two evaluation reports.

Run:
    python diagnostics/compare_question.py A004 reports/v4-eval-gemma3-1b.json reports/v5-eval-gemma3-1b.json
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def main() -> int:
    qid = sys.argv[1]
    paths = sys.argv[2:]

    for path in paths:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        row = next((r for r in data["results"] if r["id"] == qid), None)
        if row is None:
            print(f"{qid}: not in {path}")
            continue
        print("=" * 74)
        print(f"{path}")
        print("=" * 74)
        print(f"  question     : {row.get('question')}")
        print(f"  refused      : {row.get('refused')}   failed: {row.get('failed')}")
        print(f"  recall       : {row.get('keyword_recall')}")
        print(f"  citation acc : {row.get('citation_accuracy')}  "
              f"({row.get('citation_supported')}/{row.get('citation_total')})")
        print(f"  top source   : {row.get('top_source')}")
        print(f"  warnings     : {row.get('warnings')}")
        print()
        print("  ANSWER:")
        for line in str(row.get("answer_text", "")).splitlines():
            print(f"    {line}")
        print()
        print("  RETRIEVED:")
        for chunk in row.get("retrieved_chunk_ids", [])[:6]:
            print(f"    {chunk}")
        print()


if __name__ == "__main__":
    raise SystemExit(main())
