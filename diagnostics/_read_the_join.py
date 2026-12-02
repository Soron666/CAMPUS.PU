"""What does the join make of the exam schedule?

The personal source "Your register, checked against your schedules"
should say which rows of the final-exam schedule are the student's --
with the date on them.  It did not.  So this reads every row out of
the index, joins it with a register, and prints what came out.

Usage:
    python diagnostics/_read_the_join.py
"""

from __future__ import annotations

import pathlib
import sys

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
sys.path.insert(0, str(INSTALL))

from campus_pu.config import Settings  # noqa: E402
from campus_pu.corpus.store import IndexStore  # noqa: E402
from campus_pu.crosscheck import as_passage, mark, rows_from_chunks  # noqa: E402


class Course:
    def __init__(self, code: str, section: str) -> None:
        self.code = code
        self.section = section


def main() -> int:
    settings = Settings.from_env()
    index = IndexStore(settings).load()
    chunks = list(index.chunks)
    print("chunks:", len(chunks))

    rows = rows_from_chunks(chunks)
    print("rows read out of the index:", len(rows))

    by_document: dict[str, list] = {}
    for row in rows:
        by_document.setdefault(row.document, []).append(row)
    for document, group in by_document.items():
        print(f"  {len(group):4d} rows  {document}")

    register = [
        Course("CSE401", "19"),
        Course("CSE402", "19"),
        Course("CSE403", "17"),
        Course("CSE437", "19"),
        Course("CSE471", "17"),
        Course("CSE491", "19"),
    ]
    mark(rows, register)
    mine = [row for row in rows if row.mine]
    print("\nrows that are the student's own run:", len(mine))
    for row in mine[:14]:
        print("   ", row.code, "section", row.section, "|", row.summary()[:90])

    print("\n--- the passage ---")
    print(as_passage(rows, register)[:2500])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
