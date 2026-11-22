"""Print the HTML around a given class token, to see the container structure."""

from __future__ import annotations

import re
import sys
from pathlib import Path


def main() -> int:
    if len(sys.argv) < 3:
        print("usage: show_context.py <file> <class-token> [window]")
        return 2
    path = Path(sys.argv[1])
    token = sys.argv[2]
    window = int(sys.argv[3]) if len(sys.argv) > 3 else 1200
    src = path.read_text(encoding="utf-8", errors="replace")
    idx = src.find(token)
    if idx < 0:
        print(f"{token!r} not found in {path}")
        return 1
    start = max(0, idx - 400)
    print(src[start : idx + window])
    return 0


if __name__ == "__main__":
    sys.exit(main())
