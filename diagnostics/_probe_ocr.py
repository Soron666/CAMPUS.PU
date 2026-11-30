"""Read a page that is a picture, with the engines that are installed.

    python diagnostics/_probe_ocr.py

It draws a page of an exam schedule, saves it as a picture -- which is
what a scan or a photograph of a document is -- and reads it back.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from PIL import Image, ImageDraw  # noqa: E402

from campus_pu.corpus import ocr  # noqa: E402


def main() -> int:
    print("engines:", ocr.engine_report())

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
    target = Path(__file__).with_name("_ocr_probe.png")
    picture.save(str(target))

    page = ocr.read_image(target, "latin")
    print("engine:", page.engine)
    print("text:")
    print(page.text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
