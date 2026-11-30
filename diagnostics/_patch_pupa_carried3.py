"""The carried pose, in the stylesheet.

The first version of the pose was the standing cat with parts swapped
in, and it did not look like the picture:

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

And the animation the arm was given was **never written down**: the
stylesheet asked for ``pupa-carried-reach`` and no such keyframes
existed, so the arm sat still while the pose was meant to be alive.

The pose is livelier now: the arm reaches a little further and comes
back, the paw over her face moves, and the grip shifts.
"""

from __future__ import annotations

import pathlib

ROOT = pathlib.Path(r"C:\Users\Rasel-HR\.minimax-agent\projects\campus-pu")
WEB = ROOT / "campus_pu" / "api" / "web"

CSS_EDITS: list[tuple[str, str]] = [
    # The head goes further over towards the paw.
    (
        """/* The head goes over towards the paw that is covering her eye. */
.pupa.is-held .pupa-head { transform: rotate(-11deg); }
""",
        """/* The head goes over towards the paw that is covering her eye. */
.pupa.is-held .pupa-head { transform: rotate(-14deg); }
""",
    ),
    # The paw over her face gets its own motion, and the arm its own
    # keyframes -- the ones it was asked for and never given.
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

/* The arm that goes out to the side reaches a little further and comes
 * back.  It had an animation asked for it and no keyframes to answer
 * it, so it used to sit perfectly still while the rest of her moved. */
@keyframes pupa-carried-reach {
  0%   { transform: rotate(-7deg); }
  50%  { transform: rotate(0deg); }
  100% { transform: rotate(5deg); }
}

/* The paw over her face is not still: it moves a little, the way a paw
 * does when it is resting on a face it is fond of. */
@keyframes pupa-carried-paw {
  0%   { transform: rotate(-7deg) translateY(0); }
  50%  { transform: rotate(-1deg) translateY(-1.6px); }
  100% { transform: rotate(4deg) translateY(0); }
}
""",
    ),
    # The grip shifts, rather than sliding one way and stopping.
    (
        """@keyframes pupa-carried-grip {
  from { transform: translate(0, 0); }
  to { transform: translate(-0.8px, 1px); }
}
""",
        """@keyframes pupa-carried-grip {
  0%   { transform: translate(0, 0); }
  50%  { transform: translate(-0.7px, 0.9px); }
  100% { transform: translate(0.7px, -0.5px); }
}
""",
    ),
    # The new shapes: the slim arm, the thumb of a paw, the fingers of
    # the hand that is carrying her, and the shadows that put the paw
    # in front of her face rather than on it.
    (
        """.cat-hand-palm { fill: var(--cat-hand); }
""",
        """.cat-hand-palm { fill: var(--cat-hand); }

/* The arm that goes out to the side is slimmer than the arm that
 * hangs: a cat reaching out is not the same shape as a cat standing. */
.cat-limb-slim { stroke-width: 7; }

/* The thumb of a paw, so that a paw reads as a paw and not as a
 * circle. */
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
    ok = patch(WEB / "styles.css", CSS_EDITS, "cat-hand-finger")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
