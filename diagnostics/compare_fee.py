"""What did the fee question answer say, in each run?"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

REPORTS = Path(__file__).resolve().parents[1] / "reports"

RUNS = [
    ("v9  five passages", "v9-eval-gemma3-1b.json"),
    ("v10 four passages", "v10-eval-gemma3-1b.json"),
    ("v11 four passages", "v11-eval-gemma3-1b.json"),
]

QUESTION = "What is the per-credit fee for the BSc in CSE programme in BDT?"


def main() -> int:
    for label, name in RUNS:
        path = REPORTS / name
        if not path.exists():
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        print(f"\n=== {label}")
        for row in data["results"]:
            question = row.get("question", "")
            if "fee" not in question.lower() or "CSE" not in question:
                continue
            answer = " ".join((row.get("answer_text") or "").split())
            print(f"  {row['id']}  {question[:76]}")
            print(f"      {answer[:220]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
