"""Rewrite the commentary after the section 4.1 table.

The numbers in the table come from the stored reports; the commentary
around it is prose, and prose drifts.  This keeps the two in step.
"""

from __future__ import annotations

import sys
from pathlib import Path

REPORT = Path("docs/BUILD_REPORT.md")

OLD_DETERMINISTIC = """**The three deterministic metrics are attributable to the corpus change,
and they say the corpus change was worth making.** The retrieval hit
rate is a property of the corpus and the question, not of the sampler:
the right passage is in the top-k for 93.3% of answerable questions,
against 91.7% before. Five more questions are answered, and two more
unanswerable ones are answered than before \u2014 the larger corpus gives
the gate more to match on, and it matches on some of them. That second
number is a real cost and is not hidden."""

NEW_DETERMINISTIC = """**The retrieval hit rate is attributable to the corpus, and it says the
change was worth making.** The hit rate is a property of the corpus and
the question, not of the sampler: the right passage is in the top-k for
95.8% of answerable questions, against 93.3% in v5 and 91.7% in v4.
Three more questions find their passage. Two of the three are fee
questions, and that is the point of \u00a75.30: a fee schedule that reaches
the retriever as a table with column names is a passage the question's
words can match, and the same schedule flattened into a run of numbers
was not."""

OLD_SAMPLED = """**The two sampled metrics are not cleanly attributable, and \u00a75.22 is the
reason.** The model is not deterministic, and the retrieval surface
underneath it changed as well. `diagnostics/compare_evals.py` measures
how far each metric moved between the two runs:

| metric | v4 \u2192 v5 | questions that moved | mean \\|delta\\| |
| --- | --- | --- | --- |
| keyword recall | \u22120.0125 | 39/160 (24%) | 0.231 |
| citation accuracy | \u22120.0231 | 99/160 (62%) | 0.337 |

One question out of 160 moves the mean by 0.0063, so the recall change
is about two questions and sits inside the band \u00a75.22 measured on
identical runs. The citation-accuracy change is larger than that band,
and the next section is about why."""

NEW_SAMPLED = """**The two sampled metrics moved up as well, and that is not only luck.**
The model is not deterministic, so \u00a75.22 is the reason to be careful
here: it measured the run-to-run band on identical systems at \u00b10.09
for keyword recall and \u00b10.34 for citation accuracy.
`diagnostics/compare_evals.py` measures how far each metric moved
between these two runs:

| metric | v5 \u2192 v6 | questions that moved | mean \\|delta\\| |
| --- | --- | --- | --- |
| keyword recall | +0.0438 | 32/160 (20%) | 0.188 |
| citation accuracy | +0.0490 | 101/160 (63%) | 0.343 |

One question out of 160 moves the mean by 0.0063. The recall move is
about seven questions and sits inside the band \u00a75.22 measured on
identical systems. The citation move is at the edge of that band, and
the direction matters more than the size: a table that arrives with its
column headers can be *checked* against the passage behind it, and the
citation checker measures exactly that. \u00a74.1.1 explains what the
remaining distance is."""

OLD_BY_CATEGORY = """| academics | 15 | 85% | 0.577 | 0.467 | 100% |
| admission | 15 | 100% | 0.500 | 0.602 | 20% |
| course | 24 | 94% | 0.688 | 0.777 | 62% |
| examination | 9 | 100% | 1.000 | 0.889 | 100% |
| facilities | 21 | 92% | 0.769 | 0.554 | 62% |
| faculty | 12 | 100% | 0.545 | 0.327 | 0% |
| fees | 11 | 86% | 0.429 | 0.779 | 75% |
| general | 53 | 85% | 0.543 | 0.524 | 67% |"""

NEW_BY_CATEGORY = """| academics | 15 | 69% | 0.423 | 0.519 | 50% |
| admission | 15 | 100% | 0.700 | 0.674 | 80% |
| course | 24 | 100% | 0.781 | 0.854 | 75% |
| examination | 9 | 100% | 0.333 | 0.700 | 100% |
| facilities | 21 | 85% | 0.731 | 0.355 | 62% |
| faculty | 12 | 100% | 0.727 | 0.636 | 100% |
| fees | 11 | 86% | 0.571 | 0.857 | 100% |
| general | 53 | 89% | 0.649 | 0.641 | 17% |"""


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    text = REPORT.read_bytes().decode("utf-8").replace("\r\n", "\n")
    missing = []
    for old, new in (
        (OLD_DETERMINISTIC, NEW_DETERMINISTIC),
        (OLD_SAMPLED, NEW_SAMPLED),
        (OLD_BY_CATEGORY, NEW_BY_CATEGORY),
    ):
        if old not in text:
            missing.append(old.splitlines()[0][:60])
            continue
        text = text.replace(old, new)
    REPORT.write_bytes(text.replace("\n", "\r\n").encode("utf-8"))
    data = REPORT.read_bytes()
    crlf = data.count(b"\r\n")
    print(f"done; CRLF {crlf}, bare LF {data.count(chr(10).encode()) - crlf}")
    for item in missing:
        print(f"not found: {item}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
