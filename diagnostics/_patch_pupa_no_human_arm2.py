"""The stylesheet half of taking the human arm away.

PUPA's own arm goes back into the stylesheet -- the part that is put
away, the part that is shown while she is held, the animation that
reaches, the joint it turns about, the paw at the end of it and the
slimmer limb it uses.

The human hand goes out of it: the forearm, the palm, the four fingers
with their dark edges, the thumb, the shadow they cast, the grip
animation and the two colours that were only there for them.
"""

from __future__ import annotations

import pathlib

ROOT = pathlib.Path(r"C:\Users\Rasel-HR\.minimax-agent\projects\campus-pu")
CSS = ROOT / "campus_pu" / "api" / "web" / "styles.css"

EDITS: list[tuple[str, str]] = [
    # The parts of the pose that are still there.
    (
        """/* And the pose itself.
 *
 * A cat that is being carried has a paw up over her face, her head
 * cocked over towards the paw, and a hand round her chest.  The parts
 * are drawn on the cat all the time and shown only while she is held,
 * the way the loaf is drawn and shown only while she sleeps.
 *
 * **No arm reaches out.**  An arm stretched out to the side, with a
 * paw on the end of it, reads as grabbing -- and a cat that is being
 * held keeps her paws close to her. */
.pupa-carried-paw-up,
.pupa-carried-hand { display: none; }
.pupa.is-held .pupa-carried-paw-up,
.pupa.is-held .pupa-carried-hand { display: block; }
""",
        """/* And the pose itself.
 *
 * A student sent a picture of a cat being carried, and the picture is
 * this: one arm straight out to the side, the other paw up over her
 * face, and the head cocked over towards the paw.  The parts are
 * drawn on the cat all the time and shown only while she is held,
 * the way the loaf is drawn and shown only while she sleeps.
 *
 * **The somebody who is carrying her is not part of the cat.**  The
 * hand that was drawn round her chest read as a second creature
 * grabbing her, and it is gone; what is left is the cat. */
.pupa-carried-arm-out,
.pupa-carried-paw-up { display: none; }
.pupa.is-held .pupa-carried-arm-out,
.pupa.is-held .pupa-carried-paw-up { display: block; }
""",
    ),
    # The arm's own motion is back; the hand's grip is gone.
    (
        """/* The paw over her face moves a little, and the hand on her chest
 * shifts its grip. */
.pupa.is-held .pupa-carried-paw-up { animation: pupa-carried-paw 1.9s ease-in-out infinite alternate; }
.pupa.is-held .pupa-carried-hand { animation: pupa-carried-grip 2.6s ease-in-out infinite alternate; }
""",
        """/* The arm out to the side does not hold still, and the paw over her
 * face moves a little. */
.pupa.is-held .pupa-carried-arm-out { animation: pupa-carried-reach 2.3s ease-in-out infinite alternate; }
.pupa.is-held .pupa-carried-paw-up { animation: pupa-carried-paw 1.9s ease-in-out infinite alternate; }
""",
    ),
    # The joint the arm turns about is back.
    (
        """.pupa-carried-paw-up { transform-origin: 63px 47px; }
""",
        """.pupa-carried-arm-out { transform-origin: 37px 53px; }
.pupa-carried-paw-up { transform-origin: 63px 47px; }
""",
    ),
    # The paw at the end of the arm gets its outline back.
    (
        """.pupa-carried-paw-up .cat-limb { stroke: var(--cat-fur-dark); }
""",
        """.pupa-carried-paw-up .cat-limb { stroke: var(--cat-fur-dark); }
.pupa-carried-paw-out .cat-paw-pad {
  stroke: var(--cat-line);
  stroke-width: .9;
}
.pupa-carried-paw-out .cat-toe { stroke-width: 1.3; }
""",
    ),
    # The keyframes that answer the arm's animation.
    (
        """/* The paw over her face is not still: it moves a little, the way a paw
 * does when it is resting on a face it is fond of. */
""",
        """/* The arm that goes out to the side reaches a little further and comes
 * back. */
@keyframes pupa-carried-reach {
  0%   { transform: rotate(-7deg); }
  50%  { transform: rotate(0deg); }
  100% { transform: rotate(5deg); }
}

/* The paw over her face is not still: it moves a little, the way a paw
 * does when it is resting on a face it is fond of. */
""",
    ),
    # The hand's grip is gone.
    (
        """/* The hand on her chest shifts its grip.  It is a small thing, and
 * it is the thing that makes the hand look like a hand. */
@keyframes pupa-carried-grip {
  0%   { transform: translate(0, 0); }
  50%  { transform: translate(-0.7px, 0.9px); }
  100% { transform: translate(0.7px, -0.5px); }
}
""",
        "",
    ),
    # The human hand's own styles, and the slimmer limb that the arm
    # uses in their place.
    (
        """/* ── the hand that is carrying her ─────────────────────────────── */

.cat-hand-arm {
  fill: none;
  stroke: var(--cat-hand);
  stroke-width: 8;
  stroke-linecap: round;
}
.cat-hand-palm { fill: var(--cat-hand); }

/* The thumb of a paw, so that a paw reads as a paw and not as a
 * circle. */
""",
        """/* The arm that goes out to the side is slimmer than the arm that
 * hangs: a cat reaching out is not the same shape as a cat standing. */
.cat-limb-slim { stroke-width: 7; }

/* The thumb of a paw, so that a paw reads as a paw and not as a
 * circle. */
""",
    ),
    # The fingers, and the thumb of the hand.
    (
        """/* The fingers of the hand that is carrying her, wrapped round her
 * chest, and the thumb on the near side. */
.cat-hand-finger {
  fill: none;
  stroke: var(--cat-hand);
  stroke-width: 4.4;
  stroke-linecap: round;
}
/* The dark edge under each finger.  Without it the four of them run
 * together into one striped blob, which is what a hand looks like when
 * it is drawn as a shape with lines on it. */
.cat-hand-finger-edge {
  fill: none;
  stroke: var(--cat-hand-dark);
  stroke-width: 6.4;
  stroke-linecap: round;
}
.cat-hand-thumb {
  fill: var(--cat-hand);
  stroke: var(--cat-hand-dark);
  stroke-width: 1;
}
.cat-hand-palm {
  stroke: var(--cat-hand-dark);
  stroke-width: 1;
}

""",
        "",
    ),
    # The shadow the hand cast, and the line it was drawn with.
    (
        """.pupa-carried-paw-face { filter: drop-shadow(0.6px 1px 0.7px rgba(96, 54, 20, .5)); }
.pupa-carried-hand { filter: drop-shadow(0.8px 1.2px 1px rgba(96, 54, 20, .35)); }
.cat-hand-line {
  fill: none;
  stroke: var(--cat-hand-dark);
  stroke-width: 1.2;
  stroke-linecap: round;
  opacity: .7;
}
""",
        """.pupa-carried-paw-face { filter: drop-shadow(0.6px 1px 0.7px rgba(96, 54, 20, .5)); }
""",
    ),
    # The colours of the hand, with the hand.
    (
        """  /* The hand that is carrying her. */
  --cat-hand: #d59a70;
  --cat-hand-dark: #a2704c;
""",
        "",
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
    ok = patch(CSS, EDITS, "The somebody who is carrying her is not part of the cat")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
