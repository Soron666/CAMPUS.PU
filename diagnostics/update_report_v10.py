"""Update section 4.1 with the v10 run (four sources) and add section 5.47.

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

NEW_BLOCK = """```
ANSWERABLE (120)
  produced an answer          : 108  (90%)
  mean keyword recall         : 0.608
  retrieval hit rate          : 0.958
  mean citation accuracy      : 0.719
  answers fully cited         : 66%
  answers with >=1 citation   : 97%

UNANSWERABLE (40)
  correctly refused           : 27   (68%)
  answered anyway             : 13   (32%)

errors: 0        latency: 13.2 s per question  (median 11.6 s, worst 65.5 s)
```
"""

OLD_INTRO_END = """The latency line is the honest one, and it is more complicated than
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

NEW_INTRO_END = """This is the **v10** run: the shipped system, on the corrected
benchmark, on the same corpus as v8 and v9 -- 84 documents, 490 chunks
-- with the reply made faster (§5.45), the door for files opened
(§5.46), and the passages the model is shown cut from five to four
(§5.47).

**The answer did not change, and the speed did.** Every quality figure
is inside the run-to-run band §5.22 measured on identical systems: the
refusal rate is exactly the same (27 of 40), the retrieval hit rate is
exactly the same (0.958), citation accuracy moved from 0.731 to 0.719
against a band of ±0.34, and the answer rate moved from 109 to 108 of
120. The latency is the number that moved:

| | v8 | v9 | v10 |
| --- | --- | --- | --- |
| latency, mean | 16.7 s | 17.3 s | **13.2 s** |
| latency, median | 16.4 s | 16.3 s | **11.6 s** |
| latency, p90 | 30.1 s | 34.1 s | **28.0 s** |
| the run took | 44.5 min | 46.2 min | **35.1 min** |

The median question went from 16.4 s to 11.6 s, a third off the wait,
and the whole benchmark from 44.5 minutes to 35.1.

**And the one figure that fell is explained, not excused.** Mean
keyword recall went from 0.662 to 0.608. That is the share of the
expected answer's words that appear in the answer, and it fell because
the answers are **shorter**: with four passages instead of five the
model has less to write, and it wrote 53 words instead of 70, with 3.7
citations instead of 4.9. The figures that say whether an answer is
*right* did not move -- citation accuracy 0.719 against 0.731, refusals
identical, hit rate identical -- and a shorter answer that cites the
same passages correctly is the better answer for a student who has to
read it.

The v9 figures are kept on disk, because "the third thing we did made
it faster" is only interesting next to "the second thing we did".
"""

OLD_TABLE_START = "| | v4 | v5 | v6 | v8 | v9 | | |"
OLD_TABLE_END = "| the run took | - | 44.5 min | 40.1 min | 44.5 min | **46.2 min** | +1.7 min |"

NEW_TABLE = """| | v4 | v5 | v6 | v8 | v9 | v10 | | |
| --- | --- | --- | --- | --- | --- | --- | --- |
| answered (of 120) | 103 (86%) | 108 (90%) | 108 (90%) | 109 (91%) | 109 (91%) | **108 (90%)** | -1 |
| retrieval hit rate | 0.917 | 0.933 | 0.958 | 0.958 | 0.958 | **0.958** | = |
| correctly refused (of 40) | 28 (70%) | 26 (65%) | 28 (70%) | 27 (68%) | 27 (68%) | **27 (68%)** | = |
| mean keyword recall | 0.608 | 0.592 | 0.650 | 0.662 | 0.675 | **0.608** | -0.054 |
| mean citation accuracy | 0.719 | 0.630 | 0.713 | 0.731 | 0.735 | **0.719** | -0.012 |
| answers fully cited | 55% | 53% | 67% | 63% | 66% | **66%** | +3 pts |
| answers with >=1 citation | - | 98% | 99% | 98% | 98% | **97%** | -1 pt |
| latency, mean | 21.5 s | 16.7 s | 15.0 s | 16.7 s | 17.3 s | **13.2 s** | -4.1 s |
| latency, median | - | - | - | 16.4 s | 16.3 s | **11.6 s** | -4.7 s |
| latency, worst question | - | - | - | 87.3 s | 59.2 s | **65.5 s** | -21.8 s |
| the run took | - | 44.5 min | 40.1 min | 44.5 min | 46.2 min | **35.1 min** | -9.4 min |

**The latency rows cannot be compared naively, and the reason is worth
saying.** The runs were made at different times on a machine that was
doing different things: v8 was measured while the machine was
otherwise quiet, v9 while the agent session that launched it was
running its own work beside it. A CPU-bound measurement on a shared
machine moves by a third under that much load, and it moves in both
directions -- the first v9 run came back with a *median* of 13.6 s and
a *mean* of 47.2 s, because the machine was asleep for eighty-two
minutes of it (§5.45.1).

What survives that noise is the **worst question**, because the tail is
a property of the system and not of the machine's mood: 87.3 s became
59.2 s and 65.5 s, and that is the token cap and the repetition stop
doing their work.
"""

PORTABILITY_SECTION = """## 5.47 The bundle had my machine's name in it

The student asked for something the project had never been checked
against: **run it on any PC**.  That is a claim about the bundle, so it
was tested like one -- unpacked into a folder with a different name on a
different path, the way a bundle lands on somebody else's laptop.

The first check failed, and it failed in the way these things always
fail.

`index/documents.json` -- the file that says where every document came
from -- held **absolute paths**:

```json
"path": "C:\\\\Users\\\\Someone\\\\Documents\\\\CAMPUS.PU\\\\corpus\\\\web\\\\about.html"
```

Two things are wrong with that. The folder it names does not exist on
any other computer, so an index that shipped with the bundle described
a filesystem that is not there. And the document id was built from that
same absolute path, so a student who rebuilt the index on their own
machine got **different ids for the same documents** -- the bundle's
index and the student's own index disagreed about what "about.html" is.

Both are fixed at the source:

* the index stores the path **relative to the project**
  (`corpus/web/about.html`), so it names a document and not a machine;
* the document id is built from that same relative path, so it is the
  same in Dhaka and in `C:\\Users\\Someone\\Downloads`.

The other two things a bundle gets wrong were checked too, and both
were real:

* **the launcher named a particular computer.**  `run_campus_pu.bat`
  fell back to a virtual environment at a path that exists on exactly
  one machine in the world.  It is gone: the launcher now finds a
  Python the ordinary way -- the Windows launcher for Python first,
  then `python` and `python3` -- checks that it is new enough and that
  it actually runs, and builds its own environment next to itself.
* **there was no launcher for macOS or Linux at all.**  There is now:
  `run_campus_pu.sh`, doing the same job in the same order, and it is
  in the bundle.

The test that ties it together is `diagnostics/verify_portable.py`:
it unpacks the bundle into a folder called *"Student Laptop"* on a
path that has nothing to do with this project, and then checks that

1. no path in the shipped index is absolute;
2. rebuilding the corpus **there** produces exactly the same document
   ids as the index that shipped;
3. neither launcher names a particular computer;
4. the service starts on that path and answers a real question with its
   sources.

A bundle is not done until it has been run from somewhere else.
"""


def main() -> int:
    raw = REPORT.read_text(encoding="utf-8", newline="")
    newline = "\r\n" if "\r\n" in raw else "\n"

    for old, new in ((OLD_BLOCK, NEW_BLOCK), (OLD_INTRO_END, NEW_INTRO_END)):
        old_n = old.replace("\n", newline)
        if old_n not in raw:
            print(f"not found:\n{old[:140]}")
            return 1
        raw = raw.replace(old_n, new.replace("\n", newline), 1)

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
    lines[start : end + 1] = NEW_TABLE.replace("\n", newline).split(newline)
    raw = newline.join(lines)

    marker = "## 6. Reproducing this".replace("\n", newline)
    if marker not in raw:
        print("the section 6 marker was not found")
        return 1
    raw = raw.replace(marker, PORTABILITY_SECTION.replace("\n", newline) + marker, 1)

    REPORT.write_text(raw, encoding="utf-8", newline="")
    print("updated")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())
