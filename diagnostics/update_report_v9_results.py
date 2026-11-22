"""Update section 4.1 with the v9 run.

The report is CRLF, so it is edited with a script that keeps the line
endings exactly as they are.
"""

from __future__ import annotations

import sys
from pathlib import Path

REPORT = Path(__file__).resolve().parents[1] / "docs" / "BUILD_REPORT.md"

OLD_BLOCK = """```
ANSWERABLE (120)
  produced an answer          : 109  (91%)
  mean keyword recall         : 0.662
  retrieval hit rate          : 0.958
  mean citation accuracy      : 0.731
  answers fully cited         : 63%
  answers with >=1 citation   : 98%

UNANSWERABLE (40)
  correctly refused           : 27   (68%)
  answered anyway             : 13   (32%)

errors: 0        latency: 16.7 s per question
```
"""

NEW_BLOCK = """```
ANSWERABLE (120)
  produced an answer          : 109  (91%)
  mean keyword recall         : 0.675
  retrieval hit rate          : 0.958
  mean citation accuracy      : 0.735
  answers fully cited         : 66%
  answers with >=1 citation   : 98%

UNANSWERABLE (40)
  correctly refused           : 27   (68%)
  answered anyway             : 13   (32%)

errors: 0        latency: 17.3 s per question  (median 16.3 s, worst 59.2 s)
```
"""

OLD_INTRO = """This is the **v8** run: the shipped system, on the corrected benchmark,
with the tables read as tables (§5.30), the site's menus skipped
(§5.31), the refusal gate recalibrated against this corpus (§5.35), the
fallback's specific-term rule fixed (§5.36), and the personal layer
added (§5.37 to §5.44).
"""

NEW_INTRO = """This is the **v9** run: the shipped system, on the corrected benchmark,
on the same corpus as v8 -- 84 documents, 490 chunks -- with the reply
made faster (§5.45) and the door for files opened (§5.46).

**The answer did not change, and that is the point.** Every figure in
the block above is inside the run-to-run band §5.22 measured on
identical systems: the answer rate is the same (109 of 120), the
refusal rate is the same (27 of 40), the retrieval hit rate is exactly
the same (0.958), citation accuracy moved from 0.731 to 0.735 and
keyword recall from 0.662 to 0.675, both inside the band. The speed
changes were meant to change how long a question takes, and they did
not touch what the answer says.

The latency line is the honest one, and it is more complicated than
"faster". The mean is 17.3 s against v8's 16.7 s; the median is 16.3 s
against 16.4 s; the **worst question fell from 87.3 s to 59.2 s**. The
typical question is the same speed, and the reason is in §5.45: it is
dominated by the model reading a 1 200-1 600 token prompt at about
seventy tokens a second and then writing about eighty-seven tokens at
about fifteen tokens a second, on four CPU cores. What the changes
removed was the *avoidable* part -- a model reloaded after a pause, an
answer that ran to the token cap, a loop generated in full and thrown
away -- and the avoidable part was the tail.
"""

OLD_TABLE_START = "| | v4 | v5 | v6 | v8 | |"
OLD_TABLE_END = "| the run took | - | 44.5 min | 40.1 min | **44.5 min** | +4.4 min |"

NEW_TABLE = """| | v4 | v5 | v6 | v8 | v9 | | |
| --- | --- | --- | --- | --- | --- | --- |
| answered (of 120) | 103 (86%) | 108 (90%) | 108 (90%) | 109 (91%) | **109 (91%)** | = |
| retrieval hit rate | 0.917 | 0.933 | 0.958 | 0.958 | **0.958** | = |
| correctly refused (of 40) | 28 (70%) | 26 (65%) | 28 (70%) | 27 (68%) | **27 (68%)** | = |
| mean keyword recall | 0.608 | 0.592 | 0.650 | 0.662 | **0.675** | +0.013 |
| mean citation accuracy | 0.719 | 0.630 | 0.713 | 0.731 | **0.735** | +0.004 |
| answers fully cited | 55% | 53% | 67% | 63% | **66%** | +3 pts |
| answers with >=1 citation | - | 98% | 99% | 98% | **98%** | = |
| latency, mean | 21.5 s | 16.7 s | 15.0 s | 16.7 s | **17.3 s** | +0.6 s |
| latency, median | - | - | - | 16.4 s | **16.3 s** | -0.1 s |
| latency, worst question | - | - | - | 87.3 s | **59.2 s** | -28.1 s |
| the run took | - | 44.5 min | 40.1 min | 44.5 min | **46.2 min** | +1.7 min |

**The latency rows cannot be compared naively, and the reason is worth
saying.** The two runs were made at different times on a machine that
was doing different things: v8 was measured while the machine was
otherwise quiet, v9 while the agent session that launched it was
running its own work beside it. A CPU-bound measurement on a shared
machine moves by a third under that much load, and it moves in both
directions -- the first v9 run came back with a *median* of 13.6 s and
a *mean* of 47.2 s, because the machine was asleep for eighty-two
minutes of it (§5.45.1).

What survives that noise is the **worst question**, because the tail is
a property of the system and not of the machine's mood: 87.3 s became
59.2 s, and that is the token cap and the repetition stop doing their
work. The typical question did not move, and §5.45 says why.
"""


def main() -> int:
    raw = REPORT.read_text(encoding="utf-8", newline="")
    newline = "\r\n" if "\r\n" in raw else "\n"

    for old, new in (
        (OLD_BLOCK, NEW_BLOCK),
        (OLD_INTRO, NEW_INTRO),
    ):
        old_n = old.replace("\n", newline)
        new_n = new.replace("\n", newline)
        if old_n not in raw:
            print(f"not found:\n{old[:120]}")
            return 1
        raw = raw.replace(old_n, new_n, 1)

    # The table is replaced by position rather than by text: it holds a
    # minus sign that is not the ASCII one, and a script that has to
    # match it exactly is a script that breaks for no reason.
    lines = raw.split(newline)
    try:
        start = next(i for i, line in enumerate(lines) if line == OLD_TABLE_START)
    except StopIteration:
        print("the table header was not found")
        return 1
    end = next(
        (i for i, line in enumerate(lines) if i > start and line == OLD_TABLE_END), None
    )
    if end is None:
        print("the table end was not found")
        return 1
    table = NEW_TABLE.replace("\n", newline).split(newline)
    lines[start : end + 1] = table
    raw = newline.join(lines)

    REPORT.write_text(raw, encoding="utf-8", newline="")
    print("updated")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())
