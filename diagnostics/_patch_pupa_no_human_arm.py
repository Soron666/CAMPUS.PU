"""Take the **human** arm away, and put PUPA's own arm back.

The request was *"remove the grabbing arm from PUPA"*, and the arm that
was removed was PUPA's own -- the one that goes straight out to the side.
That was the wrong arm.  The one that reads as grabbing is the **human**
arm: the hand that was drawn round her chest, with a forearm coming in
from the edge of the picture and four fingers round her ribs.  It was a
second creature, and it was holding her like a claw.

So PUPA's arm goes back where it was, and the human hand and its
forearm come away -- along with the styles that only existed for it.

What is left of the carried pose is: one arm straight out to the side,
the other paw up over her face, her head cocked over towards that paw,
and the legs that dangle.  The somebody who is carrying her is not part
of the cat.
"""

from __future__ import annotations

import pathlib

ROOT = pathlib.Path(r"C:\Users\Rasel-HR\.minimax-agent\projects\campus-pu")
WEB = ROOT / "campus_pu" / "api" / "web"

HTML_EDITS: list[tuple[str, str]] = [
    # PUPA's own arm comes back.
    (
        """                <!-- There is no arm reaching out here, and there is not
                     meant to be: an arm held out to the side, with a paw
                     on the end of it, reads as grabbing.  A cat that is
                     being carried keeps her paws close to her, and the
                     student asked for the arm to be taken away. -->
""",
        """                <!-- The arm that goes out to the side.
                     This is the pose of a cat that is being carried:
                     one arm is stretched straight out, the other paw
                     comes up over her face, and her head is cocked
                     over.  It is drawn here and shown only while she
                     is held, the way the loaf is drawn and shown only
                     while she sleeps. -->
                <g class="pupa-carried-arm-out">
                  <path class="cat-limb cat-limb-arm cat-limb-slim" d="M36 52 Q24 52 15 46" />
                  <g class="pupa-carried-paw-out">
                    <ellipse class="cat-paw-pad" cx="13" cy="45" rx="5.6" ry="4.8" transform="rotate(-24 13 45)" />
                    <path class="cat-toe" d="M9.2 46.8 L7.9 48.4 M12.4 48.2 L11.4 50 M15.6 46.4 L15 48.4" />
                    <path class="cat-thumb" d="M17.8 43 Q20.6 42 20.8 44.4 Q19.8 46.4 17.6 46" />
                  </g>
                </g>
""",
    ),
    # The human arm and hand go away.
    (
        """                <!-- The hand that is carrying her.
                     A cat that is being carried is being carried by a
                     hand, and the hand is round her chest.  It is drawn
                     here and shown only while she is held. -->
                <g class="pupa-carried-hand">
                  <!-- the forearm, coming in from the right -->
                  <path class="cat-hand-arm" d="M86 60 Q82 57 79 58" />
                  <!-- the palm, behind the fingers -->
                  <path class="cat-hand-palm" d="M79 47 Q70 45 67 54 Q65 65 74 71 Q83 71 83 60 Q83 51 79 47 Z" />
                  <!-- The four fingers, wrapped round her chest.  Each one
                       has a dark edge under it, or the four of them run
                       together into a single striped blob. -->
                  <path class="cat-hand-finger-edge" d="M75 50 Q67 47 61 49" />
                  <path class="cat-hand-finger" d="M75 50 Q67 47 61 49" />
                  <path class="cat-hand-finger-edge" d="M74 57 Q66 55 60 57" />
                  <path class="cat-hand-finger" d="M74 57 Q66 55 60 57" />
                  <path class="cat-hand-finger-edge" d="M73 64 Q65 63 60 65" />
                  <path class="cat-hand-finger" d="M73 64 Q65 63 60 65" />
                  <path class="cat-hand-finger-edge" d="M72 70 Q65 70 61 71" />
                  <path class="cat-hand-finger" d="M72 70 Q65 70 61 71" />
                  <!-- the thumb, over the top of them all -->
                  <path class="cat-hand-thumb" d="M77 45 Q70 39 64 42 Q61 44 64 47 Q70 49 75 49 Z" />
                </g>
""",
        """                <!-- There is no hand round her chest, and there is not
                     meant to be: the human arm that was holding her was
                     drawn as a forearm coming in from the edge of the
                     picture with four fingers round her ribs, and it
                     read as a second creature grabbing her.  A cat that
                     is being carried is carried by somebody, and the
                     somebody is not part of the cat. -->
""",
    ),
]

CSS_EDITS: list[tuple[str, str]] = [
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
        """/* The paw over her face is not still: it moves a little, the way a
 * paw does when it is resting on a face it is fond of. */
""",
        """/* The arm that goes out to the side reaches a little further and comes
 * back. */
@keyframes pupa-carried-reach {
  0%   { transform: rotate(-7deg); }
  50%  { transform: rotate(0deg); }
  100% { transform: rotate(5deg); }
}

/* The paw over her face is not still: it moves a little, the way a
 * paw does when it is resting on a face it is fond of. */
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
    # The slimmer limb that the arm uses is back.
    (
        """/* The thumb of a paw, so that a paw reads as a paw and not as a
 * circle. */
""",
        """/* The arm that goes out to the side is slimmer than the arm that
 * hangs: a cat reaching out is not the same shape as a cat standing. */
.cat-limb-slim { stroke-width: 7; }

/* The thumb of a paw, so that a paw reads as a paw and not as a
 * circle. */
""",
    ),
    # The whole of the human hand's own styles.
    (
        """/* ── the hand that is carrying her ─────────────────────────────── */

.cat-hand-arm {
  fill: none;
  stroke: var(--cat-hand);
  stroke-width: 8;
  stroke-linecap: round;
}
.cat-hand-palm { fill: var(--cat-hand); }

/* The slimmer limb""",
        """/* The slimmer limb""",
    ),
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
    ok = True
    ok &= patch(
        WEB / "index.html",
        HTML_EDITS,
        "the somebody is not part of the cat",
    )
    ok &= patch(
        WEB / "styles.css",
        CSS_EDITS,
        "The somebody who is carrying her is not part of the cat",
    )
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
