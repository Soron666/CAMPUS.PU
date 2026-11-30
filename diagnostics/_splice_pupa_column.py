"""Add the whole column to PUPA's diagnostic.

The cat's box and the palette's box were not enough to explain an
overlap, so the thread, the floor, the composer, the command chips and
the student's own chips go in as well.  One query then answers "is she
standing on a word" with numbers instead of with a screenshot.
"""

from __future__ import annotations

import pathlib

PATH = pathlib.Path(__file__).resolve().parent.parent / "campus_pu" / "api" / "web" / "app.js"

OLD = '        palette: this.boxOf(document.getElementById("palette"))\n'
NEW = (
    '        palette: this.boxOf(document.getElementById("palette")),\n'
    '        chips: this.boxOf(document.getElementById("paletteChips")),\n'
    '        thread: this.boxOf(document.getElementById("thread")),\n'
    '        floorBox: this.boxOf(document.getElementById("pupaFloor")),\n'
    '        composer: this.boxOf(document.querySelector(".composer-wrap")),\n'
    '        personal: this.boxOf(document.getElementById("personalChips"))\n'
)

raw = PATH.read_bytes()
bom = raw.startswith(b"\xef\xbb\xbf")
text = raw.decode("utf-8-sig" if bom else "utf-8").replace("\r\n", "\n")

if "floorBox:" in text:
    print("already there")
else:
    if OLD not in text:
        raise SystemExit("could not find the diagnostic")
    text = text.replace(OLD, NEW, 1)
    out = text.replace("\n", "\r\n").encode("utf-8")
    if bom:
        out = b"\xef\xbb\xbf" + out
    PATH.write_bytes(out)
    print("patched")
