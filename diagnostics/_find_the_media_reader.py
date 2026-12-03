"""Where does the media of a WhatsApp message become text?

The bridge keeps the files that arrive with the messages and writes
their paths into the messages it records.  Something has to read those
files and put their text into the record, so that a question about a
file is answered from the file.

This lists the places that mention media, with the lines around them,
so that the reader is found rather than guessed at.

Usage:
    python diagnostics/_find_the_media_reader.py
"""

from __future__ import annotations

import pathlib
import re
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = pathlib.Path(r"C:\Users\Rasel-HR\.minimax-agent\projects\campus-pu\campus_pu")

PATTERN = re.compile(r"media", re.I)
INTEREST = re.compile(r"def |pdf|text|note|read|extract|ocr", re.I)


def main() -> int:
    for path in sorted(ROOT.rglob("*.py")):
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        for number, line in enumerate(lines, 1):
            if not PATTERN.search(line):
                continue
            if not INTEREST.search(line):
                continue
            print(f"{path.relative_to(ROOT)}:{number}: {line.strip()[:110]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
