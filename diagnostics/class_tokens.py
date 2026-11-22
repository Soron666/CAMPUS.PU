"""List every distinct class token in the saved web corpus, most used first."""

from __future__ import annotations

import collections
import re
import sys
from pathlib import Path

CLASS_RE = re.compile(r'class="([^"]*)"', re.IGNORECASE)


def main() -> int:
    counter: collections.Counter[str] = collections.Counter()
    for path in sorted(Path("corpus/web").glob("*.html")):
        src = path.read_text(encoding="utf-8", errors="replace")
        for match in CLASS_RE.finditer(src):
            for token in match.group(1).split():
                counter[token] += 1
    print(f"{len(counter)} distinct class tokens")
    for token, count in counter.most_common(80):
        print(f"{count:6d}  {token}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
