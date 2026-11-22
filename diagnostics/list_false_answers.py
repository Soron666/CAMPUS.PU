"""List the questions a report answered that the benchmark says are unanswerable.

The benchmark marks 40 questions as unanswerable: the corpus does not
cover them, and the right answer is "I could not find that".  A run that
answers one of them is a false answer, and each one is worth reading --
it says what the gate let through and what the fallback then quoted.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def _flag(row: dict, key: str) -> bool:
    value = row.get(key)
    if isinstance(value, str):
        return value.strip().lower() in {"true", "1", "yes"}
    return bool(value)


def main() -> int:
    path = Path(sys.argv[1])
    data = json.loads(path.read_text(encoding="utf-8"))
    rows = data["results"]

    answered_unanswerable = [
        row for row in rows if not _flag(row, "answerable") and not _flag(row, "refused")
    ]
    refused_answerable = [
        row for row in rows if _flag(row, "answerable") and _flag(row, "refused")
    ]

    print(f"{path.name}")
    print(
        f"  answered although the corpus is silent : {len(answered_unanswerable)}"
    )
    print(f"  refused although the corpus knows it   : {len(refused_answerable)}")
    print()

    for row in answered_unanswerable:
        print(f"--- {row['id']}  {row.get('category', '')}")
        print(f"    question : {row.get('question', '')}")
        print(f"    expected : {row.get('expected_answer', '(none -- unanswerable)')}")
        print(f"    answered : {(row.get('answer_excerpt') or row.get('answer_text') or '')[:240]}")
        sources = row.get("sources") or []
        for source in sources[:2]:
            print(
                f"      {source.get('label', '')} {source.get('document', '')}"
                f" / {source.get('section', '')}"
            )
        print()

    for row in refused_answerable:
        print(f"--- {row['id']}  refused, but the corpus knows it")
        print(f"    question : {row.get('question', '')}")
        print(f"    expected : {str(row.get('expected_answer', ''))[:160]}")
        print()

    return 0


if __name__ == "__main__":
    sys.exit(main())
