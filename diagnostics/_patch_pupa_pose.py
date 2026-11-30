"""The last of the carried pose: a longer arm, a hand that reads, and a
glass that is actually held.

Looking at the first close shot of the new pose showed three things
that were close but not right:

* the arm that goes out to the side was too short -- in the picture it
  reaches well past the body, and it reaches level with the shoulder
  rather than sloping down;
* the hand was a blob with a sausage stuck to it, and a hand has
  fingers and a wrist and not a sausage;
* the glass she looks through while she is searching floated beside
  her instead of being held, because its handle stopped short of her
  paw.
"""

from __future__ import annotations

import pathlib

ROOT = pathlib.Path(r"C:\Users\Rasel-HR\.minimax-agent\projects\campus-pu")
HTML = ROOT / "campus_pu" / "api" / "web" / "index.html"

EDITS: list[tuple[str, str]] = [
    # The arm goes out further and level.
    (
        """                <g class="pupa-carried-arm-out">
                  <path class="cat-limb cat-limb-arm" d="M37 53 Q22 51 13 43" />
                  <g class="pupa-carried-paw-out">
                    <circle class="cat-paw-pad" cx="13" cy="42" r="4.6" />
                    <path class="cat-toe" d="M10.4 43.6 L9.6 45.4 M13 44.4 L12.4 46.2 M15.6 43.2 L15 45" />
                  </g>
                </g>
""",
        """                <g class="pupa-carried-arm-out">
                  <path class="cat-limb cat-limb-arm" d="M37 51 Q20 50 9 43" />
                  <g class="pupa-carried-paw-out">
                    <circle class="cat-paw-pad" cx="9" cy="42" r="4.8" />
                    <path class="cat-toe" d="M6.2 43.4 L5.2 45.2 M8.8 44.6 L8 46.4 M11.6 43.6 L11 45.4" />
                  </g>
                </g>
""",
    ),
    # The hand: a palm with fingers round her chest and a wrist that
    # goes off towards the edge of the page.
    (
        """                <g class="pupa-carried-hand">
                  <path class="cat-hand-arm" d="M85 61 L74 58" />
                  <path class="cat-hand-palm" d="M74 50 Q62 47 59 58 Q58 68 68 69 Q75 67 75 58 Z" />
                  <path class="cat-hand-line" d="M62 53 Q69 55 73 59 M61 59 Q68 61 72 64" />
                </g>
""",
        """                <g class="pupa-carried-hand">
                  <path class="cat-hand-arm" d="M84 62 L73 59" />
                  <path class="cat-hand-palm" d="M76 49 Q63 45 59 57 Q56 69 67 71 Q76 70 78 59 Z" />
                  <path class="cat-hand-line" d="M63 52 Q70 54 75 58 M61 58 Q69 60 74 63 M61 64 Q68 65 72 67" />
                </g>
""",
    ),
    # The glass, held by the paw: the handle reaches the paw.
    (
        """                <g class="pupa-prop pupa-prop-magnifier">
                  <circle class="cat-lens-glass" cx="73" cy="55" r="7.4" />
                  <circle class="cat-lens-ring" cx="73" cy="55" r="7.4" />
                  <path class="cat-lens-handle" d="M68.6 59.4 L69.2 70" />
                </g>
""",
        """                <g class="pupa-prop pupa-prop-magnifier">
                  <circle class="cat-lens-glass" cx="74" cy="51" r="7.4" />
                  <circle class="cat-lens-ring" cx="74" cy="51" r="7.4" />
                  <path class="cat-lens-handle" d="M69.4 56.5 L68.8 71.5" />
                </g>
""",
    ),
]


def main() -> int:
    raw = HTML.read_bytes()
    crlf = raw.count(b"\r\n") > raw.count(b"\n") / 2
    text = raw.decode("utf-8").replace("\r\n", "\n")
    if "M37 51 Q20 50 9 43" in text:
        print("already patched")
        return 0
    for old, new in EDITS:
        if old not in text:
            print("NOT FOUND:", old.splitlines()[0][:70])
            return 1
        text = text.replace(old, new, 1)
    out = text.replace("\n", "\r\n") if crlf else text
    HTML.write_bytes(out.encode("utf-8"))
    print("patched index.html")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
