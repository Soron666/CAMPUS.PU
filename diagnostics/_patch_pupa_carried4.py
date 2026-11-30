"""The carried pose, drawn the way the picture shows it.

The pose was the standing cat with three parts swapped in, and it read
as a standing cat: she had her feet on the floor, her legs straight
down, and the three new parts were shapes rather than things.

So the pose is drawn again, as a pose:

* **She is not standing on anything.**  The legs that reach the floor
  are put away and two legs that dangle are shown instead: bent at the
  knee, the feet turned back, and ending well above the line she
  stands on.  This is the change that makes her read as *carried*
  rather than as standing with a hand in the way.

* **The paw over her face** sits on the eye itself and not on the ear
  above it, and it has an outline of its own.  A paw in the colour of
  the face is not a paw over the face -- it is a face.

* **The hand** is a hand: a palm, four fingers wrapped round her chest
  and a thumb over the top.  Each finger has a dark edge under it, or
  the four of them run together into one striped blob.

The arm that goes out to the side keeps its reach, and its paw gets an
outline too.
"""

from __future__ import annotations

import pathlib

ROOT = pathlib.Path(r"C:\Users\Rasel-HR\.minimax-agent\projects\campus-pu")
WEB = ROOT / "campus_pu" / "api" / "web"

HTML_EDITS: list[tuple[str, str]] = [
    # The far leg, and the far leg that dangles instead of it.
    (
        """                <!-- the far leg, behind the body -->
                <g class="pupa-leg pupa-leg-back">
                  <path class="cat-limb cat-limb-back" d="M40 88 L38 112" />
                  <ellipse class="cat-foot" cx="38" cy="115" rx="6" ry="3.4" />
                </g>
""",
        """                <!-- the far leg, behind the body -->
                <g class="pupa-leg pupa-leg-back">
                  <path class="cat-limb cat-limb-back" d="M40 88 L38 112" />
                  <ellipse class="cat-foot" cx="38" cy="115" rx="6" ry="3.4" />
                </g>

                <!-- The far leg that dangles while she is being carried.
                     She is not standing on anything, so the leg that
                     reaches the floor is put away and this one is shown
                     instead: bent at the knee, the foot turned back, and
                     ending well above the line she stands on. -->
                <g class="pupa-carried-leg pupa-carried-leg-back">
                  <path class="cat-limb cat-limb-back" d="M41 87 Q34 93 35 101" />
                  <ellipse class="cat-foot cat-paw-back" cx="33.8" cy="103" rx="5.2" ry="3.1"
                           transform="rotate(-30 33.8 103)" />
                </g>
""",
    ),
    # The near leg, and the near leg that dangles instead of it.
    (
        """                <!-- the near leg -->
                <g class="pupa-leg pupa-leg-front">
                  <path class="cat-limb" d="M62 88 L64 112" />
                  <ellipse class="cat-foot" cx="64" cy="115" rx="6" ry="3.4" />
                </g>
""",
        """                <!-- the near leg -->
                <g class="pupa-leg pupa-leg-front">
                  <path class="cat-limb" d="M62 88 L64 112" />
                  <ellipse class="cat-foot" cx="64" cy="115" rx="6" ry="3.4" />
                </g>

                <!-- The near leg that dangles while she is being carried.
                     It is bent and turned back, and the foot hangs below
                     the knee rather than standing on the floor. -->
                <g class="pupa-carried-leg pupa-carried-leg-front">
                  <path class="cat-limb" d="M57 88 Q63 94 61 102" />
                  <ellipse class="cat-foot" cx="59" cy="104" rx="5.4" ry="3.2"
                           transform="rotate(24 59 104)" />
                </g>
""",
    ),
    # The paw over the face: on the eye, and outlined.
    (
        """                  <g class="pupa-carried-paw-up">
                    <path class="cat-limb cat-limb-arm" d="M63 46 Q69 33 60 26" />
                    <g class="pupa-carried-paw-face">
                      <ellipse class="cat-paw-pad" cx="57" cy="23" rx="6.2" ry="5.6" transform="rotate(24 57 23)" />
                      <path class="cat-toe" d="M52.4 19 L50.6 16.6 M55.8 17 L55.6 14.2 M59.6 17.6 L61.6 15.2" />
                      <path class="cat-thumb" d="M62 26 Q64.8 27 64 29.2 Q61.6 30.2 60.4 28" />
                    </g>
                  </g>
""",
        """                  <g class="pupa-carried-paw-up">
                    <path class="cat-limb cat-limb-arm" d="M62 48 Q70 38 62 29" />
                    <g class="pupa-carried-paw-face">
                      <ellipse class="cat-paw-pad" cx="56.5" cy="25" rx="6" ry="5.2"
                               transform="rotate(16 56.5 25)" />
                      <path class="cat-toe" d="M52 22 L51 18.8 M55.6 20 L55.8 16.6 M59.2 21 L61 17.8" />
                      <path class="cat-thumb" d="M61.8 28 Q64.6 28.6 63.8 30.8 Q61 32 59.6 29.6" />
                    </g>
                  </g>
""",
    ),
    # The hand: a palm, four fingers and a thumb.
    (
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
        """                <g class="pupa-carried-hand">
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
    ),
    # The arm that goes out to the side, and the paw at the end of it.
    (
        """                <g class="pupa-carried-arm-out">
                  <path class="cat-limb cat-limb-arm cat-limb-slim" d="M36 52 Q23 51 13 45" />
                  <g class="pupa-carried-paw-out">
                    <ellipse class="cat-paw-pad" cx="10" cy="44" rx="5.6" ry="4.8" transform="rotate(-24 10 44)" />
                    <path class="cat-toe" d="M6.2 45.8 L4.9 47.4 M9.4 47.2 L8.4 49 M12.6 45.4 L12 47.4" />
                    <path class="cat-thumb" d="M14.8 42 Q17.6 41 17.8 43.4 Q16.8 45.4 14.6 45" />
                  </g>
                </g>
""",
        """                <g class="pupa-carried-arm-out">
                  <path class="cat-limb cat-limb-arm cat-limb-slim" d="M36 52 Q24 52 15 46" />
                  <g class="pupa-carried-paw-out">
                    <ellipse class="cat-paw-pad" cx="13" cy="45" rx="5.6" ry="4.8" transform="rotate(-24 13 45)" />
                    <path class="cat-toe" d="M9.2 46.8 L7.9 48.4 M12.4 48.2 L11.4 50 M15.6 46.4 L15 48.4" />
                    <path class="cat-thumb" d="M17.8 43 Q20.6 42 20.8 44.4 Q19.8 46.4 17.6 46" />
                  </g>
                </g>
""",
    ),
]

CSS_EDITS: list[tuple[str, str]] = [
    # She is not standing on anything while she is carried.
    (
        """.pupa.is-held .pupa-leg-front { animation: pupa-dangle-leg 1.9s ease-in-out infinite alternate; }
.pupa.is-held .pupa-leg-back { animation: pupa-dangle-leg-b 1.9s ease-in-out infinite alternate; }
""",
        """.pupa.is-held .pupa-torso { animation: pupa-writhe 1.4s ease-in-out infinite; }

/* **She is not standing on anything.**  The legs that reach the floor
 * are put away while she is carried, and the legs that dangle are
 * shown instead: bent at the knee, the feet turned back, and ending
 * well above the line she stands on.  A cat that is carried and still
 * has her feet on the floor is a cat that is standing with a hand in
 * the way, and that is what this pose used to look like. */
.pupa-carried-leg { display: none; }
.pupa.is-held .pupa-carried-leg { display: block; }
.pupa.is-held .pupa-leg-front,
.pupa.is-held .pupa-leg-back { display: none; }
.pupa-carried-leg-back { transform-origin: 41px 87px; }
.pupa-carried-leg-front { transform-origin: 57px 88px; }
.pupa.is-held .pupa-carried-leg-front { animation: pupa-carried-leg-sway 2.1s ease-in-out infinite alternate; }
.pupa.is-held .pupa-carried-leg-back { animation: pupa-carried-leg-sway-b 2.4s ease-in-out infinite alternate; }
""",
    ),
    (
        """@keyframes pupa-dangle-leg {
  from { transform: rotate(-6deg); }
  to { transform: rotate(5deg); }
}
""",
        """@keyframes pupa-dangle-leg {
  from { transform: rotate(-6deg); }
  to { transform: rotate(5deg); }
}

/* The dangling legs sway, and they sway against each other. */
@keyframes pupa-carried-leg-sway {
  0%   { transform: rotate(-6deg); }
  100% { transform: rotate(5deg); }
}
@keyframes pupa-carried-leg-sway-b {
  0%   { transform: rotate(5deg); }
  100% { transform: rotate(-6deg); }
}
""",
    ),
    # The paw over the face, and the paw at the end of the arm: an
    # outline each, so that a paw is not a patch of the same colour.
    (
        """.pupa-carried-paw-face .cat-paw-pad { fill: var(--cat-fur-dark); }
.pupa-carried-paw-face .cat-toe { stroke: var(--cat-fur); opacity: .9; }
.pupa-carried-paw-up .cat-limb { stroke: var(--cat-fur-dark); }
""",
        """.pupa-carried-paw-face .cat-paw-pad {
  fill: var(--cat-fur-dark);
  stroke: var(--cat-line);
  stroke-width: .9;
}
.pupa-carried-paw-face .cat-toe {
  stroke: var(--cat-fur);
  stroke-width: 1.4;
  opacity: .95;
}
.pupa-carried-paw-up .cat-limb { stroke: var(--cat-fur-dark); }
.pupa-carried-paw-out .cat-paw-pad {
  stroke: var(--cat-line);
  stroke-width: .9;
}
.pupa-carried-paw-out .cat-toe { stroke-width: 1.3; }
""",
    ),
    # The fingers of the hand: a finger with an edge under it.
    (
        """.cat-hand-finger {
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
""",
        """.cat-hand-finger {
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
    ok &= patch(WEB / "index.html", HTML_EDITS, "pupa-carried-leg-back")
    ok &= patch(WEB / "styles.css", CSS_EDITS, "cat-hand-finger-edge")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
