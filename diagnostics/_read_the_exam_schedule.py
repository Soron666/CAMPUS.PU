"""What does the exam schedule say, and what does the index hold of it?

The student asked "which exam is next" and the assistant said it could
not find it -- while the exam schedule PDF was in the corpus all the
time.  So this reads the PDF's own text out of the index and prints
it, so that what is *there* can be compared with what the retriever
*finds*.

Usage:
    python diagnostics/_read_the_exam_schedule.py
"""

from __future__ import annotations

import json
import pathlib
import sys

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
sys.path.insert(0, str(INSTALL))

INDEX = INSTALL / "index" / "chunks.jsonl"


def main() -> int:
    wanted = sys.argv[1:] or ["final-schedule", "exam"]
    found: dict[str, list[dict]] = {}
    for line in INDEX.open(encoding="utf-8"):
        try:
            chunk = json.loads(line)
        except json.JSONDecodeError:
            continue
        source = str(chunk.get("source") or chunk.get("path") or "")
        if not any(word in source for word in wanted):
            continue
        found.setdefault(source, []).append(chunk)

    for source, chunks in found.items():
        print("=" * 72)
        print(source, f"({len(chunks)} chunks)")
        print("=" * 72)
        for chunk in chunks[:3]:
            for key in ("source", "section", "authority", "page", "text", "content"):
                if key in chunk:
                    value = chunk[key]
                    if isinstance(value, str) and len(value) > 1200:
                        value = value[:1200] + " ..."
                    print(f"  {key}: {value}")
            print("  " + "-" * 60)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
