"""Take the grabbing arm away.

The carried pose had an arm stretched straight out to the side, with a
paw on the end of it.  The student looked at it and said: *remove the
grabbing arm from PUPA*.

And they are right: an arm held out like that reads as reaching for
something, and a cat that is being carried is being carried -- her paws
are close to her.  So the arm is taken away, and with it everything
that only existed for it: the paw at the end of it, the animation that
was asked for it and the keyframes that answered it, the joint it
turned about, and the slimmer limb that only it used.

What is left of the pose is the paw up over her face, her head cocked
over towards it, the hand round her chest, and the legs that dangle.
"""

from __future__ import annotations

import pathlib

ROOT = pathlib.Path(r"C:\Users\Rasel-HR\.minimax-agent\projects\campus-pu")
WEB = ROOT / "campus_pu" / "api" / "web"

HTML_EDITS: list[tuple[str, str]] = [
    (
        """
                <!-- The arm that goes out to the side.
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
        """
                <!-- There is no arm reaching out here, and there is not
                     meant to be: an arm held out to the side, with a paw
                     on the end of it, reads as grabbing.  A cat that is
                     being carried keeps her paws close to her, and the
                     student asked for the arm to be taken away. -->
""",
    ),
]

CSS_EDITS: list[tuple[str, str]] = [
    # The parts of the pose that are still there.
    (
        """/* And the pose itself.
 *
 * A student sent a picture of a cat being carried, and the picture is
 * this: one arm straight out to the side, the other paw up over her
 * face, and the head cocked over towards the paw.  The parts are
 * drawn on the cat all the time and shown only while she is held,
 * the way the loaf is drawn and shown only while she sleeps. */
.pupa-carried-arm-out,
.pupa-carried-paw-up,
.pupa-carried-hand { display: none; }
.pupa.is-held .pupa-carried-arm-out,
.pupa.is-held .pupa-carried-paw-up,
.pupa.is-held .pupa-carried-hand { display: block; }
""",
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
    ),
    # The arm's own motion.
    (
        """/* The arm out to the side does not hold still, the paw over her face
 * moves a little, and the hand on her chest shifts its grip. */
.pupa.is-held .pupa-carried-arm-out { animation: pupa-carried-reach 2.3s ease-in-out infinite alternate; }
.pupa.is-held .pupa-carried-paw-up { animation: pupa-carried-paw 1.9s ease-in-out infinite alternate; }
""",
        """/* The paw over her face moves a little, and the hand on her chest
 * shifts its grip. */
.pupa.is-held .pupa-carried-paw-up { animation: pupa-carried-paw 1.9s ease-in-out infinite alternate; }
""",
    ),
    # The joint the arm turned about.
    (
        """.pupa-carried-arm-out { transform-origin: 37px 53px; }
.pupa-carried-paw-up { transform-origin: 63px 47px; }
""",
        """.pupa-carried-paw-up { transform-origin: 63px 47px; }
""",
    ),
    # The paw at the end of the arm.
    (
        """.pupa-carried-paw-up .cat-limb { stroke: var(--cat-fur-dark); }
.pupa-carried-paw-out .cat-paw-pad {
  stroke: var(--cat-line);
  stroke-width: .9;
}
.pupa-carried-paw-out .cat-toe { stroke-width: 1.3; }
""",
        """.pupa-carried-paw-up .cat-limb { stroke: var(--cat-fur-dark); }
""",
    ),
    # The keyframes that answered the arm's animation.
    (
        """/* The arm that goes out to the side reaches a little further and comes
 * back.  It had an animation asked for it and no keyframes to answer
 * it, so it used to sit perfectly still while the rest of her moved. */
@keyframes pupa-carried-reach {
  0%   { transform: rotate(-7deg); }
  50%  { transform: rotate(0deg); }
  100% { transform: rotate(5deg); }
}

""",
        "",
    ),
    # The slimmer limb that only the arm used.
    (
        """/* The arm that goes out to the side is slimmer than the arm that
 * hangs: a cat reaching out is not the same shape as a cat standing. */
.cat-limb-slim { stroke-width: 7; }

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
    ok &= patch(WEB / "index.html", HTML_EDITS, "Pupa has no paw on the end of it")
    ok &= patch(WEB / "styles.css", CSS_EDITS, "**No arm reaches out.**")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
