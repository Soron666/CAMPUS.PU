"""Print the answers of the last replay, one question at a time."""

from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

TEXT = Path(__file__).with_name("_replay_transcript.txt")


def main() -> int:
    raw = TEXT.read_text(encoding="utf-8")
    for block in raw.split("=" * 70):
        if "Q: " not in block:
            continue
        question = block.split("Q: ")[1].split("\n")[0]
        match = re.search(r"'answer': (.*?), 'speech':", block, re.S)
        answer = ""
        if match:
            try:
                answer = ast.literal_eval(match.group(1).strip())
            except Exception:  # noqa: BLE001 - a broken line is not worth failing over
                answer = match.group(1)[:2000]
        provider = re.search(r"'provider': '([^']*)'", block)
        refused = re.search(r"'refused': (True|False)", block)
        print("=" * 60)
        print("Q:", question)
        print(
            "provider:",
            provider.group(1) if provider else "?",
            "| refused:",
            refused.group(1) if refused else "?",
        )
        print(answer[:700])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
