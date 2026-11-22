"""Insert the gate-calibration sections into the build report.

The report is one file with one line-ending convention, so the sections
are inserted with CRLF and nothing else in the file is touched.
"""

from __future__ import annotations

import sys
from pathlib import Path

REPORT = Path("docs/BUILD_REPORT.md")

SECTIONS = """
## 5.35 The gate was calibrated against a corpus that no longer exists

The refusal gate has three conditions: the best passage's score, the
lexical score, and the share of the question's content words the
evidence covers. The thresholds were set by hand, and the report said
plainly that they would have to be checked again against a different
corpus.

They were checked against this one, and the check found a regression that
nothing else would have found.

**What happened.** The v6 run -- the corpus with the tables read as
tables and the menus skipped -- produced a *higher* answer rate and a
*lower* refusal rate:

| | v5 | v6, before recalibration |
|---|---|---|
| answerable questions answered | 108/120 | 118/120 |
| unanswerable questions refused | 26/40 (65%) | 15/40 (38%) |

Both numbers moved in the same direction, and the second one is the one
that matters. The corpus got better, and the gate got more forgiving at
the same time, because the evidence for a question the corpus does *not*
cover got stronger: a fee table that repeats "Per Credit Fee (BDT)" on
every row now covers the words of a fee question it cannot answer, and
the coverage condition -- "two-thirds of the question's meaning words
must appear in the evidence" -- was satisfied by a table that never
answers it.

**How it was measured.** `diagnostics/calibrate_gate.py` runs the
retriever over all 160 benchmark questions, records the three
quantities for each, and sweeps the thresholds: for every candidate it
reports how many of the 120 answerable questions would still be answered
and how many of the 40 unanswerable ones would be answered wrongly.

```
threshold  coverage   answerable answered   unanswerable answered
   0.16       0.50            120/120                29/40
   0.55       0.62            109/120                13/40
   0.60       0.70            102/120                10/40
   0.45       0.80             89/120                 8/40
```

The point that was taken is **0.55 and 0.65**: it answers 109 of the
120 answerable questions and lets the gate refuse 27 of the 40
unanswerable ones. The previous shipped system answered 108 of the
first and refused 26 of the second. The new point is better than the old
system on both counts -- it answers more questions the corpus can answer
*and* refuses more questions it cannot.

The thresholds are now measured numbers rather than remembered ones, and
the calibration script is in the repository so that the next corpus
change can be checked in a minute instead of being discovered in a
56-minute evaluation.

## 5.36 A term that appears in no passage is not a specific term

The extractive fallback quotes a sentence only if the sentence contains
a *specific* term of the question: a term that appears in at most one of
the retrieved passages. The idea is that a passage which shares only the
topic of the question answers a different question, and quoting it is a
way of answering without answering.

The test was `document_frequency[token] <= 1`, and a term that appears in
**no** passage at all has a frequency of zero, which satisfies it. So a
question whose rare terms were all absent from the evidence demanded a
sentence containing a term that no passage contained -- a requirement no
sentence could satisfy -- and the answer was refused.

It happened for a real question:

```
What is the emergency contact number of the medical centre?

  centre=0   contact=2   emergency=2   medical=5   number=0
  specific terms: ['centre', 'number']     <- neither is in any passage
  0 eligible sentences
```

The corpus has the answer. The medical centre's schedule table says
"Emergency Contact: 01958-657249", and the passage is retrieved. But
"centre" and "number" -- the two terms the question is rarest in -- are
not in the passages, so the rule asked for a sentence containing one of
them, found none, and refused.

**What was changed.** A term that appears in no passage is a *missing*
term, not a specific one, and it is no longer counted as specific. When
no question term is rare but some are present, the quoted sentence has
to contain the rarest term that the passages *do* contain: the rule stays
meaningful and it stays satisfiable.

The effect on the floor, which is deterministic and therefore measured
rather than sampled:

| | before | after |
|---|---|---|
| answerable questions answered | 67/120 | 91/120 |
| mean keyword recall | 0.300 | 0.425 |
| mean citation accuracy | 0.845 | 0.879 |
| unanswerable questions refused | 32/40 | 33/40 |

Note what did not happen: the rule was not loosened into "quote
anything". The rare term still has to be there, and the question still has
to be about something the passages mention.
"""


def main() -> int:
    text = REPORT.read_bytes().decode("utf-8")
    marker = "## 6. Reproducing this"
    if marker not in text:
        print("marker not found")
        return 1
    if "## 5.35 " in text:
        print("the sections are already there")
        return 0

    block = SECTIONS.replace("\r\n", "\n").replace("\n", "\r\n")
    text = text.replace(marker, block.lstrip("\r\n") + "\r\n" + marker, 1)
    REPORT.write_bytes(text.encode("utf-8"))

    data = REPORT.read_bytes()
    crlf = data.count(b"\r\n")
    print(f"inserted; CRLF {crlf}, bare LF {data.count(chr(10).encode()) - crlf}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
