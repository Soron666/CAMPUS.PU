"""Draw the carried pose properly.

The first version of the carried pose was the standing cat with parts
swapped in, and it did not look like the picture:

* the arm out to the side was a thick stroke with a blob on the end --
  it needed to be slim, and to end in a **paw** with a thumb and three
  toes, not a circle;
* the paw over her face was a circle: it needed to be a paw, tilted,
  with the toes pointing up over her forehead the way the picture has
  them, and a shadow under it so that it reads as being *in front* of
  her face;
* the hand on her chest was a mitten with a sausage: it needed to be a
  palm with **four fingers** wrapped round her and a thumb on the near
  side, and a forearm that tapers towards the wrist.

The pose is also livelier now: the arm reaches a little further and
comes back, the paw over her face moves, and the grip shifts.
"""

from __future__ import annotations

import pathlib

ROOT = pathlib.Path(r"C:\Users\Rasel-HR\.minimax-agent\projects\campus-pu")
WEB = ROOT / "campus_pu" / "api" / "web"

HTML_EDITS: list[tuple[str, str]] = [
    # The arm out to the side, and the paw at the end of it.
    (
        """                <g class="pupa-carried-arm-out">
                  <path class="cat-limb cat-limb-arm" d="M37 51 Q20 50 9 43" />
                  <g class="pupa-carried-paw-out">
                    <circle class="cat-paw-pad" cx="9" cy="42" r="4.8" />
                    <path class="cat-toe" d="M6.2 43.4 L5.2 45.2 M8.8 44.6 L8 46.4 M11.6 43.6 L11 45.4" />
                  </g>
                </g>
""",
        """                <g class="pupa-carried-arm-out">
                  <path class="cat-limb cat-limb-arm cat-limb-slim" d="M36 52 Q23 51 13 45" />
                  <g class="pupa-carried-paw-out">
                    <ellipse class="cat-paw-pad" cx="10" cy="44" rx="5.6" ry="4.8" transform="rotate(-24 10 44)" />
                    <path class="cat-toe" d="M6.2 45.8 L4.9 47.4 M9.4 47.2 L8.4 49 M12.6 45.4 L12 47.4" />
                    <path class="cat-thumb" d="M14.8 42 Q17.6 41 17.8 43.4 Q16.8 45.4 14.6 45" />
                  </g>
                </g>
""",
    ),
    # The hand on her chest: a palm, four fingers and a thumb.
    (
        """                <g class="pupa-carried-hand">
                  <path class="cat-hand-arm" d="M84 62 L73 59" />
                  <path class="cat-hand-palm" d="M76 49 Q63 45 59 57 Q56 69 67 71 Q76 70 78 59 Z" />
                  <path class="cat-hand-line" d="M63 52 Q70 54 75 58 M61 58 Q69 60 74 63 M61 64 Q68 65 72 67" />
                </g>
""",
        """                <g class="pupa-carried-hand">
                  <path class="cat-hand-arm" d="M86 57 L77 55" />
                  <path class="cat-hand-palm" d="M79 47 Q67 44 62 54 Q58 66 69 71 Q80 71 81 58 Z" />
                  <path class="cat-hand-finger" d="M65 49 Q73 51 79 55" />
                  <path class="cat-hand-finger" d="M62.5 54 Q70 56 78 59" />
                  <path class="cat-hand-finger" d="M62 59 Q69 61 76 63" />
                  <path class="cat-hand-finger" d="M64 64 Q70 66 75 67" />
                  <path class="cat-hand-thumb" d="M73 46 Q80 44 81 49 Q81 54 76 55 Q72 52 73 46 Z" />
                </g>
""",
    ),
    # The paw over her face: a paw, with the toes up over her forehead.
    (
        """                  <g class="pupa-carried-paw-up">
                    <path class="cat-limb cat-limb-arm" d="M63 47 Q69 36 61 29" />
                    <g class="pupa-carried-paw-face">
                      <circle class="cat-paw-pad" cx="57.5" cy="24" r="5.4" />
                      <path class="cat-toe" d="M54.2 20.4 L52.8 18.4 M57.5 19.2 L57.5 17 M60.8 20.4 L62.2 18.4" />
                    </g>
                  </g>
""",
        """                  <g class="pupa-carried-paw-up">
                    <path class="cat-limb cat-limb-arm" d="M63 46 Q69 33 60 26" />
                    <g class="pupa-carried-paw-face">
                      <ellipse class="cat-paw-pad" cx="57" cy="23" rx="6.2" ry="5.6" transform="rotate(24 57 23)" />
                      <path class="cat-toe" d="M52.4 19 L50.6 16.6 M55.8 17 L55.6 14.2 M59.6 17.6 L61.6 15.2" />
                      <path class="cat-thumb" d="M62 26 Q64.8 27 64 29.2 Q61.6 30.2 60.4 28" />
                    </g>
                  </g>
""",
    ),
]

CSS_EDITS: list[tuple[str, str]] = [
    # The new shapes.
    (
        """/* The hand on her chest shifts its grip.  It is a small thing, and
 * it is the thing that makes the hand look like a hand. */
@keyframes pupa-carried-grip {
  from { transform: translate(0, 0); }
  to { transform: translate(-0.8px, 1px); }
}
""",
        """/* The hand on her chest shifts its grip.  It is a small thing, and
 * it is the thing that makes the hand look like a hand. */
@keyframes pupa-carried-grip {
  0%   { transform: translate(0, 0); }
  50%  { transform: translate(-0.7px, 0.9px); }
  100% { transform: translate(0.7px, -0.5px); }
}

/* The arm out to the side is slimmer than the arm that hangs: a cat
 * reaching out is not the same shape as a cat standing. */
.cat-limb-slim { stroke-width: 7; }

/* The thumb of a paw, and the paw's own outline, so that a paw reads
 * as a paw and not as a circle. */
.cat-thumb {
  fill: var(--cat-fur);
  stroke: var(--cat-line);
  stroke-width: 0.9;
}

/* The fingers of the hand that is carrying her, wrapped round her
 * chest, and the thumb on the near side. */
.cat-hand-finger {
  fill: none;
  stroke: var(--cat-hand-dark);
  stroke-width: 2.1;
  stroke-linecap: round;
  opacity: .8;
}
.cat-hand-thumb {
  fill: var(--cat-hand);
  stroke: var(--cat-hand-dark);
  stroke-width: 0.9;
}

/* A paw that is in front of her face has to be in front of it.  The
 * shadow is what says so: without it the paw is a patch of the same
 * colour lying on her eye. */
.pupa-carried-paw-face { filter: drop-shadow(0.6px 1px 0.7px rgba(96, 54, 20, .5)); }
.pupa-carried-hand { filter: drop-shadow(0.8px 1.2px 1px rgba(96, 54, 20, .35)); }
""",
    ),
    # A livelier pose: she reaches a little further and comes back.
    (
        """@keyframes pupa-carried-reach {
  from { transform: rotate(-5deg); }
  to { transform: rotate(3deg); }
}
""",
        """@keyframes pupa-carried-reach {
  0%   { transform: rotate(-7deg); }
  50%  { transform: rotate(0deg); }
  100% { transform: rotate(5deg); }
}
""",
    ),
    # The paw over her face moves a little, and the head is cocked
    # further over towards it.
    (
        """/* The head goes over towards the paw that is covering her eye. */
.pupa.is-held .pupa-head { transform: rotate(-11deg); }
""",
        """/* The head goes over towards the paw that is covering her eye. */
.pupa.is-held .pupa-head { transform: rotate(-14deg); }
""",
    ),
    (
        """.pupa.is-held .pupa-carried-paw-up { animation: pupa-dangle 1.7s ease-in-out infinite alternate; }
""",
        """.pupa.is-held .pupa-carried-paw-up { animation: pupa-carried-paw 1.9s ease-in-out infinite alternate; }
""",
    ),
    (
        """@keyframes pupa-dangle {
  from { transform: rotate(-7deg); }
  to { transform: rotate(4deg); }
}
""",
        """@keyframes pupa-dangle {
  from { transform: rotate(-7deg); }
  to { transform: rotate(4deg); }
}

/* The paw over her face is not still: it moves a little, the way a
 * paw does when it is resting on a face it is fond of. */
@keyframes pupa-carried-paw {
  0%   { transform: rotate(-7deg) translateY(0); }
  50%  { transform: rotate(-1deg) translateY(-1.6px); }
  100% { transform: rotate(4deg) translateY(0); }
}
""",
    ),
]


def patch(path: pathlib.Path, edits: list[tuple[str, str]], marker: str) -> bool:
    """Apply the edits to one file, keeping the endings it already had."""
    raw = path.read_bytes()
    crlf = raw.count(b"\r\n") > raw.count(b"\n") / 2
    text = raw.decode("utf-8").replace("\r\n", "\n")
    if marker in text:
        print(f"{path.name}: already patched")
        return False
    for old, new in edits:
        if old not in text:
            print(f"{path.name}: NOT FOUND -- {old.splitlines()[0][:70]}")
            return False
        text = text.replace(old, new, 1)
    out = text.replace("\n", "\r\n") if crlf else text
    path.write_bytes(out.encode("utf-8"))
    print(f"{path.name}: patched ({len(edits)} edits)")
    return True


def main() -> int:
    ok = True
    ok &= patch(WEB / "index.html", HTML_EDITS, "cat-hand-finger")
    ok &= patch(WEB / "styles.css", CSS_EDITS, "cat-hand-finger")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
