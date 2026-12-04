"""What chunks does the teacher's marks sheet have, and where is the student?

The student asked "my marks 403" and the answer was the register's
"no result for CSE403" -- because the retriever offered the file's
*label* and another student's row, and never the row that carries the
student's own id.

This prints every chunk of the two marks sheets, so that the chunk that
holds "241337037" can be seen and the question of what the retriever
can reach with the words of the question can be answered.

Usage:
    python diagnostics/_the_marks_file_chunks.py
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
    print("documents:", len(getattr(index, "documents", []) or []))
    chunks = list(getattr(index, "chunks", []) or [])
    print("chunks:", len(chunks))

    for chunk in chunks:
        doc_id = str(getattr(chunk, "doc_id", "") or "")
        if "marks" not in doc_id.lower():
            continue
        text = str(getattr(chunk, "text", "") or "")
        flag = " <== THE STUDENT" if STUDENT_ID in text else ""
        print("-" * 74)
        print(f"{getattr(chunk, 'chunk_id', '')} | {getattr(chunk, 'title', '')}{flag}")
        print(text[:400])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
