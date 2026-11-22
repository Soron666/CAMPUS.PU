"""Rewrite section 4.2 -- the floor -- from the stored report."""

from __future__ import annotations

import sys
from pathlib import Path

REPORT = Path("docs/BUILD_REPORT.md")

OLD_BLOCK = """```
ANSWERABLE (120)
  produced an answer          : 64   (53%)
  mean keyword recall         : 0.258
  retrieval hit rate          : 0.933
  mean citation accuracy      : 0.813
  answers fully cited         : 75%
  answers with >=1 citation   : 100%

UNANSWERABLE (40)
  correctly refused           : 35   (87.5%)
  answered anyway             : 5    (12.5%)

errors: 0        latency: 46 ms per question
```"""

NEW_BLOCK = """```
ANSWERABLE (120)
  produced an answer          : 91   (76%)
  mean keyword recall         : 0.425
  retrieval hit rate          : 0.958
  mean citation accuracy      : 0.879
  answers fully cited         : 78%
  answers with >=1 citation   : 100%

UNANSWERABLE (40)
  correctly refused           : 33   (82%)
  answered anyway             : 7    (18%)

errors: 0        latency: 22 ms per question
```"""

OLD_BY_CATEGORY = """| academics | 15 | 46% | 0.115 | 0.385 | 100% |
| admission | 15 | 50% | 0.200 | 0.417 | 100% |
| course | 24 | 50% | 0.438 | 0.406 | 88% |
| examination | 9 | 67% | 0.667 | 0.500 | 100% |
| facilities | 21 | 54% | 0.269 | 0.462 | 50% |
| faculty | 12 | 55% | 0.273 | 0.523 | 100% |
| fees | 11 | 86% | 0.071 | 0.643 | 100% |
| general | 53 | 51% | 0.245 | 0.395 | 100% |"""

NEW_BY_CATEGORY = """| academics | 15 | 54% | 0.346 | 0.455 | 100% |
| admission | 15 | 70% | 0.300 | 0.700 | 80% |
| course | 24 | 94% | 0.625 | 0.792 | 88% |
| examination | 9 | 100% | 1.000 | 0.833 | 100% |
| facilities | 21 | 54% | 0.269 | 0.474 | 62% |
| faculty | 12 | 91% | 0.455 | 0.697 | 100% |
| fees | 11 | 100% | 0.643 | 1.000 | 100% |
| general | 53 | 74% | 0.372 | 0.661 | 67% |"""

OLD_PROSE = """**The floor's recall fell, from 0.342 to 0.258, and the cause is
measured, not guessed.** Two things changed at once \u2014 the corpus and the
provider's question-echo rule (\u00a75.27) \u2014 so the second was isolated by
re-running the whole benchmark with the echo check switched off and
nothing else changed:"""

NEW_PROSE = """**The floor's recall fell, from 0.342 to 0.258, and the cause was
measured, not guessed.** Two things changed at once \u2014 the corpus and the
provider's question-echo rule (\u00a75.27) \u2014 so the second was isolated by
re-running the whole benchmark with the echo check switched off and
nothing else changed:"""


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    text = REPORT.read_bytes().decode("utf-8").replace("\r\n", "\n")
    missing = []
    for old, new in (
        (OLD_BLOCK, NEW_BLOCK),
        (OLD_BY_CATEGORY, NEW_BY_CATEGORY),
        (OLD_PROSE, NEW_PROSE),
    ):
        if old not in text:
            missing.append(old.splitlines()[0][:60])
            continue
        text = text.replace(old, new, 1)

    # The paragraph that concluded the floor's story: it is now the story
    # of the floor recovering.
    old_tail = """The echo rule accounts for **none** of it. The corpus repair accounts
for all of it, and the mechanism is specific."""
    new_tail = """The echo rule accounts for **none** of it. The corpus repair accounted
for all of it at the time, and the mechanism was specific: the floor was
refusing questions the corpus could answer, because the rule that decides
which sentence may be quoted was calibrated against the old corpus's
passage statistics.

**In v6 the floor recovers, and by more than it lost.** Keyword recall
is back to 0.425 (from 0.258), the answer rate is 91 of 120 (from 64),
the citation accuracy is 0.879 (from 0.813), and the refusal rate on
the unanswerable half is 82% (from 87.5% -- two fewer refusals, and
those two are the price of answering twenty-seven more answerable
questions). Two changes did that: the specific-term rule was fixed
(\u00a75.36), and the fee tables now arrive with their labels
(\u00a75.30). The measurement is in \u00a75.36; the rest of this section
describes the defect as it stood."""
    if old_tail in text:
        text = text.replace(old_tail, new_tail, 1)
    else:
        missing.append("the floor's concluding paragraph")

    REPORT.write_bytes(text.replace("\n", "\r\n").encode("utf-8"))
    data = REPORT.read_bytes()
    crlf = data.count(b"\r\n")
    print(f"done; CRLF {crlf}, bare LF {data.count(chr(10).encode()) - crlf}")
    for item in missing:
        print(f"not found: {item}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
