"""The rules of the row being the passage.

Two more rules for the same round: the student's own row is the passage
the model reads, and it is read first.

Usage:
    python diagnostics/_patch_the_rules_of_the_row.py
"""

from __future__ import annotations

import pathlib
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = pathlib.Path(__file__).resolve().parents[1]

RULES = '''174. **The student's own row is the passage.** A marks sheet holds a
    row for every student of the class, and the model has to pick one
    out of thirty -- from **two copies** of the same sheet, one of them
    posted before the mark was written in. So it quoted the name of the
    file, or it refused. For a question about the student's own mark in
    a course the question names, the passage shown is that row, under
    the name of the document it came from: the name is what makes the
    passage answerable ("my marks" is a question about a file), and the
    row is what the file says. The row is in the passage, so the
    citation still points at the file, and the rest of the sheet was
    never about the student.
175. **The most specific evidence is read first.** The record's passage
    says the transcript holds no grade for the course -- true, and the
    reason the row was looked for -- and a model that reads that first
    opens its answer with the absence of a grade and gives the mark
    second. So the row is the first thing the model reads, and the
    record's passage says "not yet" and says why: a course of the
    running semester has its marks given in a sheet before they are
    entered in the transcript.
'''


def main() -> int:
    agents = ROOT / "AGENTS.md"
    raw = agents.read_bytes()
    eol = b"\r\n" if b"\r\n" in raw else b"\n"
    marker = b"## Things that are known to be awkward"
    if marker not in raw:
        raise SystemExit("the heading is not in AGENTS.md")
    if b"174. **The student's own row is the passage.**" in raw:
        print("  already done: the rules of the row are in AGENTS.md")
        return 0
    rules = RULES.replace("\n", eol.decode()).encode("utf-8")
    agents.write_bytes(raw.replace(marker, rules + marker, 1))
    print("  patched: AGENTS.md (the rules of the row)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
