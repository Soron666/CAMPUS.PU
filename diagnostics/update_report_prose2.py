"""Rewrite the paragraph that introduces the results block.

The report is CRLF, so it is edited with a script that keeps the line
endings exactly as they are.
"""

from __future__ import annotations

import sys
from pathlib import Path

REPORT = Path(__file__).resolve().parents[1] / "docs" / "BUILD_REPORT.md"

OLD = """This is the **v11** run: the shipped system, on the corrected
benchmark, on the same corpus as v8, v9 and v10 -- 84 documents, 490
chunks -- with the reply made faster (§5.45), the door for files opened
(§5.46), the passages the model is shown cut from five to four (§5.48)
and the index made independent of the machine that built it (§5.47).

**v10 and v11 are the same system measured twice**, on the same corpus
and with the same settings -- v10 before the index was made portable
and v11 after -- and they agree on everything that says whether an
answer is *right*: the refusal rate is 27 of 40 in both, the retrieval
hit rate is 0.958 in both, the keyword recall is 0.608 in both, and the
citation accuracy is 0.719 and 0.729. That is what "the change did not
touch the answers" looks like when it is measured twice.

**The answer did not change, and the speed did.** Every quality figure
is inside the run-to-run band §5.22 measured on identical systems: the
refusal rate is exactly the same (27 of 40), the retrieval hit rate is
exactly the same (0.958), citation accuracy moved from 0.731 to 0.729
against a band of ±0.34, and the answer rate moved from 109 to 107 of
120. The latency is the number that moved:
"""

NEW = """This is the **v12** run: the shipped system, on the corrected
benchmark, on the same corpus as every run before it -- 84 documents,
490 chunks -- with the reply made faster (§5.45), the door for files
opened (§5.46) and the index made independent of the machine that built
it (§5.47).

**The answer did not change, and the speed did.** Every quality figure
is inside the run-to-run band §5.22 measured on identical systems: the
refusal rate is exactly the same (27 of 40), the retrieval hit rate is
exactly the same (0.958), citation accuracy moved from 0.731 to 0.729
against a band of ±0.34, and the answer rate moved from 109 to 107 of
120. The latency is the number that moved:

**v10 and v11 are in this table because they are the negative
result.** They are the same benchmark with four passages shown to the
model instead of five, and they are **29% faster** -- and they are not
what ships, because on the one question every student asks, the model
with four passages quoted the total tuition fee instead of the labelled
per-credit figure, in 7 runs out of 8 (§5.48). The benchmark figures
barely moved, which is exactly why the negative result is worth
publishing: the average did not catch it and the browser check did.
"""


def main() -> int:
    raw = REPORT.read_text(encoding="utf-8", newline="")
    newline = "\r\n" if "\r\n" in raw else "\n"

    old = OLD.replace("\n", newline)
    if old not in raw:
        print("the paragraph was not found")
        return 1
    raw = raw.replace(old, NEW.replace("\n", newline), 1)
    REPORT.write_text(raw, encoding="utf-8", newline="")
    print("updated")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())
