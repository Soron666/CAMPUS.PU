"""List every class token that contains a furniture-ish word, with counts.

Used to decide which class names the HTML loader may safely treat as site
furniture.  Only tokens that are *containers* or *links* should be skipped;
a token that names real content must never be skipped.
"""

from __future__ import annotations

import collections
import re
import sys
from pathlib import Path

CLASS_RE = re.compile(r'class="([^"]*)"', re.IGNORECASE)
WORDS = ("nav", "menu", "tab", "crumb", "pagin", "pager", "side", "foot", "head")


def main() -> int:
    counter: collections.Counter[str] = collections.Counter()
    for path in sorted(Path("corpus/web").glob("*.html")):
        src = path.read_text(encoding="utf-8", errors="replace")
        for match in CLASS_RE.finditer(src):
            for token in match.group(1).split():
                if any(w in token.lower() for w in WORDS):
                    counter[token] += 1
    print(f"{len(counter)} furniture-ish class tokens\n")
    for token, count in counter.most_common():
        print(f"{count:6d}  {token}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
