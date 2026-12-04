"""The student's own row, exactly as the chunk holds it.

"my marks 403" was answered with the register and "CSE403 marks" was
answered with a wall of rows in which the student's own row had lost its
mark.  The chunk is printed here in full, block by block, so that the
row is seen as the retriever sees it.

Usage:
    python diagnostics/_the_student_s_own_row.py
"""

from __future__ import annotations

import pathlib
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
sys.path.insert(0, str(INSTALL))

STUDENT_ID = "241337037"


def main() -> int:
    from campus_pu.config import Settings
    from campus_pu.corpus.store import IndexStore

    settings = Settings.from_env()
    index = IndexStore(settings).load()
    for chunk in getattr(index, "chunks", []) or []:
        doc_id = str(getattr(chunk, "doc_id", "") or "")
        if "cse403" not in doc_id.lower():
            continue
        text = str(getattr(chunk, "text", "") or "")
        if STUDENT_ID not in text:
            continue
        print("=" * 74)
        print(f"{getattr(chunk, 'chunk_id', '')} | {getattr(chunk, 'title', '')}")
        print(f"length: {len(text)}")
        for number, block in enumerate(text.split("\n\n")):
            if block.strip():
                print(f"  [{number}] {block.strip()[:200]!r}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
