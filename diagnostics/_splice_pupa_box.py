"""Measure the cat against the words, instead of guessing.

PUPA's rule is that she never stands on a word.  That rule was being
kept by eye: the floor band was 132px tall, the cat was some other
height, and nobody could say whether she overlapped the command chips
without looking at a screenshot.

So the diagnostic grows: the cat's own box and the palette's box go
into the ``data-pupa`` attribute, and the browser can be asked for the
numbers.  A rule that cannot be measured is a rule that is only kept
when the window happens to be the right size.

The attribute is a diagnostic, not an interface: nothing reads it except
the checks and the person debugging.
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
JS = ROOT / "campus_pu" / "api" / "web" / "app.js"

B = chr(92)

OLD = """        pointing: !!this.pointing,
        walking: this.walking,
        why: this.note
      };"""

NEW = """        pointing: !!this.pointing,
        walking: this.walking,
        why: this.note,
        box: this.box(),
        palette: this.boxOf(document.getElementById("palette")),
        chips: this.boxOf(document.getElementById("paletteChips")),
        thread: this.boxOf(document.getElementById("thread")),
        floorBox: this.boxOf(document.getElementById("pupaFloor")),
        composer: this.boxOf(document.querySelector(".composer-wrap")),
        personal: this.boxOf(document.getElementById("personalChips"))
      };"""

HELPERS = """
    // The box of an element, as four numbers, or nothing when there is
    // no element.  It is how a check can ask whether the cat is
    // standing on a word rather than whether she looks like it.
    boxOf: function (node) {
      if (!node) return null;
      var r = node.getBoundingClientRect();
      return [
        Math.round(r.left), Math.round(r.top),
        Math.round(r.right), Math.round(r.bottom)
      ];
    },

    // The cat's own box.
    box: function () {
      if (!el.pupa) return null;
      return this.boxOf(el.pupa);
    },
"""


def read(path: Path) -> tuple[str, bool]:
    raw = path.read_bytes()
    bom = raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8-sig" if bom else "utf-8")
    return text.replace("\r\n", "\n"), bom


def write(path: Path, text: str, bom: bool) -> None:
    out = text.replace("\n", "\r\n").encode("utf-8")
    if bom:
        out = b"\xef\xbb\xbf" + out
    path.write_bytes(out)


js, bom = read(JS)

if "boxOf: function" not in js:
    if OLD not in js:
        raise SystemExit("could not find the diagnostic")
    js = js.replace(OLD, NEW, 1)
    anchor = """    // She turns to face where she is going."""
    if anchor not in js:
        raise SystemExit("could not find the place for the helpers")
    js = js.replace(anchor, HELPERS.strip("\n") + "\n\n" + anchor, 1)

write(JS, js, bom)
print("the diagnostic now carries the cat's box and the palette's")
