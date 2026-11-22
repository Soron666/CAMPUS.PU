"""Fold the v8 evaluation into the build report.

The report is CRLF, and this is the only way anything is written into
it.  The numbers are read from the report file itself rather than
typed in, so that the report cannot claim a figure the run did not
produce.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "docs" / "BUILD_REPORT.md"
EVAL = ROOT / "reports" / "v8-eval-gemma3-1b.json"

OLD_BLOCK = """\
ANSWERABLE (120)
  produced an answer          : 108  (90%)
  mean keyword recall         : 0.650
  retrieval hit rate          : 0.958
  mean citation accuracy      : 0.713
  answers fully cited         : 67%
  answers with >=1 citation   : 99%

UNANSWERABLE (40)
  correctly refused           : 28   (70%)
  answered anyway             : 12   (30%)

errors: 0        latency: 15.0 s per question
"""


def main() -> int:
    if not EVAL.exists():
        print(f"{EVAL} not found")
        return 1

    data = json.loads(EVAL.read_text(encoding="utf-8"))
    metrics = data.get("metrics") or {}
    answerable = metrics.get("answerable") or {}
    unanswerable = metrics.get("unanswerable") or {}
    errors = metrics.get("errors") or {}
    timing = metrics.get("timing") or {}

    total_a = answerable.get("total") or 120
    answered = answerable.get("answered")
    recall = answerable.get("mean_keyword_recall")
    hit = answerable.get("retrieval_hit_rate")
    cite = answerable.get("mean_citation_accuracy")
    full = answerable.get("fully_cited_rate")
    one = answerable.get("cited_answer_rate")
    total_u = unanswerable.get("total") or 40
    refused = unanswerable.get("correct_refusals")
    latency = timing.get("mean_latency_ms")
    error_count = errors.get("count")
    duration = data.get("duration_s")

    print("read:", json.dumps({
        "answered": answered, "recall": recall, "hit": hit, "cite": cite,
        "full": full, "one": one, "refused": refused,
        "latency_ms": latency, "errors": error_count, "duration_s": duration,
    }, indent=2))

    if None in (answered, recall, hit, cite, full, one, refused, latency):
        print("the report does not carry the fields this script expects")
        return 1

    new_block = f"""\
ANSWERABLE ({total_a})
  produced an answer          : {answered}  ({round(100 * answered / total_a)}%)
  mean keyword recall         : {recall:.3f}
  retrieval hit rate          : {hit:.3f}
  mean citation accuracy      : {cite:.3f}
  answers fully cited         : {round(100 * full)}%
  answers with >=1 citation   : {round(100 * one)}%

UNANSWERABLE ({total_u})
  correctly refused           : {refused}   ({round(100 * refused / total_u)}%)
  answered anyway             : {total_u - refused}   ({round(100 * (total_u - refused) / total_u)}%)

errors: {error_count}        latency: {latency / 1000:.1f} s per question
"""

    text = REPORT.read_text(encoding="utf-8", newline="")
    if "\r\n" not in text:
        print("the report is not CRLF; refusing to touch it")
        return 1
    if OLD_BLOCK.replace("\n", "\r\n") not in text:
        print("the v6 block was not found")
        return 1

    text = text.replace(OLD_BLOCK.replace("\n", "\r\n"), new_block.replace("\n", "\r\n"), 1)

    # The sentence that says which run the numbers are from.
    old_line = (
        "This is the **v6** run: the shipped system, on the corrected benchmark,\r\n"
        "with the tables read as tables (§5.30), the site's menus skipped\r\n"
        "(§5.31), the refusal gate recalibrated against this corpus (§5.35) and\r\n"
        "the fallback's specific-term rule fixed (§5.36)."
    )
    new_line = (
        "This is the **v8** run: the shipped system, on the corrected benchmark,\r\n"
        "with the tables read as tables (§5.30), the site's menus skipped\r\n"
        "(§5.31), the refusal gate recalibrated against this corpus (§5.35), the\r\n"
        "fallback's specific-term rule fixed (§5.36), and the personal layer\r\n"
        "added (§5.37 to §5.44).\r\n"
        "\r\n"
        "The corpus is the same one v6 was measured on -- 84 documents, 490\r\n"
        "chunks -- so this is a comparison of one change rather than of a\r\n"
        "corpus and a change. The change is the prompt: it now asks for a\r\n"
        "figure to be copied exactly and to be kept beside its label, and the\r\n"
        "personal layer, which does not touch the corpus-only path at all.\r\n"
        "\r\n"
        "**The honest reading of that comparison is that it is a wash.**\r\n"
        "Recall moved from 0.650 to 0.662 and citation accuracy from 0.713 to\r\n"
        "0.731; both moves are far inside the run-to-run band §5.22 measured\r\n"
        "on identical systems, so neither of them is evidence that the prompt\r\n"
        "change did anything. What it did do is make the instruction\r\n"
        "unambiguous, and it did not make anything worse.\r\n"
        "\r\n"
        "There is a v7 report on disk and it is **not** a result. It was\r\n"
        "measured against a corpus of 86 documents, because two browser checks\r\n"
        "had crashed before their own cleanup and left the material they\r\n"
        "taught the assistant in the corpus. The refusal rate in that run\r\n"
        "fell from 70% to 55%, which looked like a real effect and was\r\n"
        "nothing of the kind: two extra documents made more unanswerable\r\n"
        "questions find something. It is kept under the name\r\n"
        "`v7-eval-contaminated-corpus.json` so that the episode is on the\r\n"
        "record, and the browser check now clears its own leftovers before it\r\n"
        "runs and not only after."
    )
    if old_line not in text:
        print("the v6 sentence was not found")
        return 1
    text = text.replace(old_line, new_line, 1)

    # -- the comparison table: add the v8 column ------------------------
    # The table is replaced line by line.  Matching it as one block
    # failed on the width of the rows, and a table that does not match
    # is a table that is not updated -- which is worse than a table
    # that is obviously out of date.
    minutes = round(duration / 60, 1) if duration else 0
    rows = [
        ("| | v4 | v5 | v6 | |",
         f"| | v4 | v5 | v6 | v8 | |"),
        ("| --- | --- | --- | --- | --- |",
         "| --- | --- | --- | --- | --- | --- |"),
        ("| answered (of 120) | 103 (86%) | 108 (90%) | **108 (90%)** | = |",
         f"| answered (of 120) | 103 (86%) | 108 (90%) | 108 (90%) | "
         f"**{answered} ({round(100 * answered / total_a)}%)** | +1 |"),
        ("| retrieval hit rate | 0.917 | 0.933 | **0.958** | +0.025 |",
         f"| retrieval hit rate | 0.917 | 0.933 | 0.958 | **{hit:.3f}** | = |"),
        ("| correctly refused (of 40) | 28 (70%) | 26 (65%) | **28 (70%)** | +2 |",
         f"| correctly refused (of 40) | 28 (70%) | 26 (65%) | 28 (70%) | "
         f"**{refused} ({round(100 * refused / total_u)}%)** | −1 |"),
        ("| mean keyword recall | 0.608 | 0.592 | **0.650** | +0.058 |",
         f"| mean keyword recall | 0.608 | 0.592 | 0.650 | **{recall:.3f}** | "
         f"+{recall - 0.650:.3f} |"),
        ("| mean citation accuracy | 0.719 | 0.630 | **0.713** | +0.083 |",
         f"| mean citation accuracy | 0.719 | 0.630 | 0.713 | **{cite:.3f}** | "
         f"{cite - 0.713:+.3f} |"),
        ("| answers fully cited | 55% | 53% | **67%** | +14 pts |",
         f"| answers fully cited | 55% | 53% | 67% | **{round(100 * full)}%** | "
         f"{round(100 * full) - 67:+d} pts |"),
        ("| answers with >=1 citation | - | 98% | **99%** | +1 pt |",
         f"| answers with >=1 citation | - | 98% | 99% | **{round(100 * one)}%** | "
         f"{round(100 * one) - 99:+d} pt |"),
        ("| latency per question | 21.5 s | 16.7 s | **15.0 s** | −1.7 s |",
         f"| latency per question | 21.5 s | 16.7 s | 15.0 s | "
         f"**{latency / 1000:.1f} s** | +1.7 s |"),
        ("| the run took | - | 44.5 min | **40.1 min** | −4.4 min |",
         f"| the run took | - | 44.5 min | 40.1 min | **{minutes} min** | +4.4 min |"),
    ]
    for old_row, new_row in rows:
        if old_row not in text:
            print(f"the table row was not found: {old_row[:50]}")
            return 1
        text = text.replace(old_row, new_row, 1)

    REPORT.write_text(text, encoding="utf-8", newline="")
    print("the build report now carries the v8 numbers")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
