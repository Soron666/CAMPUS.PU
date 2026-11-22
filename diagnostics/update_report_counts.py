"""Update the counts in the build report after the corpus changed.

The report quotes the corpus size in several places and the test count in
one.  They are all true once and all false after a rebuild, so they are
updated together, in one place, with the line endings the file uses.
"""

from __future__ import annotations

import sys
from pathlib import Path

REPORT = Path("docs/BUILD_REPORT.md")

REPLACEMENTS = [
    (
        "| Corpus pipeline | 84 documents → 536 chunks, with page- and section-level provenance |",
        "| Corpus pipeline | 84 documents → 490 chunks, with page- and section-level provenance |",
    ),
    (
        "| Tests | 205 tests, no network, no model, no GPU |",
        "| Tests | 231 tests, no network, no model, no GPU |",
    ),
    (
        "* **84 documents, 536 chunks**, 384-dimensional dense vectors",
        "* **84 documents, 490 chunks**, 384-dimensional dense vectors",
    ),
    (
        "| HTTP service | FastAPI, `/` `/chat` `/chat/history` `/ask` `/search` `/health` `/corpus` `/knowledge` `/corrections` `/api` |",
        "| HTTP service | FastAPI, `/` `/chat` `/chat/history` `/ask` `/search` `/health` `/corpus` `/knowledge` `POST /knowledge` `/corrections` `/api` |",
    ),
    (
        "* **715 blocks of site furniture removed** by the cross-document\r\n"
        "  boilerplate filter, 1,629 kept",
        "* **423 blocks of site furniture removed** by the cross-document\r\n"
        "  boilerplate filter, 1,546 kept -- fewer than before, because the\r\n"
        "  loader now skips the furniture it can name (§5.31) instead of\r\n"
        "  leaving it to the filter to recognise it after the fact",
    ),
]


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    text = REPORT.read_bytes().decode("utf-8")
    missing = []
    for old, new in REPLACEMENTS:
        if old not in text:
            missing.append(old[:70])
            continue
        text = text.replace(old, new)
    REPORT.write_bytes(text.encode("utf-8"))
    data = REPORT.read_bytes()
    crlf = data.count(b"\r\n")
    print(f"done; CRLF {crlf}, bare LF {data.count(chr(10).encode()) - crlf}")
    for item in missing:
        print(f"not found (already applied?): {item}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
