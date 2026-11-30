"""Prove the whole path: a scanned page goes in, the text comes out.

    python diagnostics/_probe_ocr_pdf.py

A picture is saved as a PDF -- which is what a scan is: a PDF whose
pages carry no characters -- and the loader is asked to read it.  The
answer has to be the text of the page, not an empty document.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from PIL import Image, ImageDraw  # noqa: E402

from campus_pu.corpus.loaders import load_document  # noqa: E402


def main() -> int:
    lines = [
        "FINAL Examination Schedule",
        "Course Code: CSE401   Section: 19",
        "Date: 18 January 27 Friday   Time: 10:30 AM - 12:30 PM",
        "Room: 215   Invigilator: mubashwir, wahid",
    ]
    picture = Image.new("RGB", (1400, 420), "white")
    draw = ImageDraw.Draw(picture)
    for number, line in enumerate(lines):
        draw.text((60, 60 + number * 70), line, fill="black")

    target = Path(__file__).with_name("_ocr_probe.pdf")
    picture.save(str(target), "PDF")

    document = load_document(target)
    print("source type:", document.source_type, "| pages:", document.page_count)
    print("text read from the scan:")
    print(document.text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
