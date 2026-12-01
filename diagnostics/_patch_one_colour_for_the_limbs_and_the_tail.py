"""One colour for the limbs and the tail, and an edge so they still read.

The student asked for PUPA's two legs, her two arms and her tail to be
**the same colour**.  They were not: the far leg, the far arm and the
tail stem were drawn in a darker fur (``--cat-fur-dark``) while
everything else was in ``--cat-fur``, so half the cat looked like a
different animal.

Making them the same colour is only half the job.  A limb in the colour
of the body, coming out of the body, has no edge where it meets it -- and
a tail in the colour of the body *is* the body.  So each of them is given
an **outline** in the colour the drawing already uses for its lines (the
whiskers, the toes, the mouth), which is the rule this project has
already learned the hard way: *a paw over the face has an outline of its
own, or it is a patch of the same colour lying on her eye*.

The outline of a stroked shape is a second, wider stroke underneath it.
The outline of a filled shape is a stroke on the shape itself.

Both files are CRLF and stay CRLF.

Run this once; it is atomic per file.
"""

from __future__ import annotations

import pathlib
import sys

WEB = pathlib.Path(
    r"C:\Users\Rasel-HR\.minimax-agent\projects\campus-pu\campus_pu\api\web"
)

MARKER = "cat-limb-outline"

# ----------------------------------------------------------------------
# index.html: the outline paths, put under the shapes they belong to.
# ----------------------------------------------------------------------

HTML_EDITS: tuple[tuple[str, str], ...] = (
    # The tail of the standing cat.
    (
        '''                <g class="pupa-tail">
                  <path class="cat-tail-stem" d="M38 84 C 25 90 17 78 24 68" />
''',
        '''                <g class="pupa-tail">
                  <path class="cat-tail-outline" d="M38 84 C 25 90 17 78 24 68" />
                  <path class="cat-tail-stem" d="M38 84 C 25 90 17 78 24 68" />
''',
    ),
    # The far leg.
    (
        '''                <g class="pupa-leg pupa-leg-back">
                  <path class="cat-limb cat-limb-back" d="M40 88 L38 112" />
''',
        '''                <g class="pupa-leg pupa-leg-back">
                  <path class="cat-limb-outline" d="M40 88 L38 112" />
                  <path class="cat-limb cat-limb-back" d="M40 88 L38 112" />
''',
    ),
    # The far leg that dangles while she is carried.
    (
        '''                <g class="pupa-carried-leg pupa-carried-leg-back">
                  <path class="cat-limb cat-limb-back" d="M41 87 Q34 93 35 101" />
''',
        '''                <g class="pupa-carried-leg pupa-carried-leg-back">
                  <path class="cat-limb-outline" d="M41 87 Q34 93 35 101" />
                  <path class="cat-limb cat-limb-back" d="M41 87 Q34 93 35 101" />
''',
    ),
    # The far arm.
    (
        '''                <g class="pupa-arm pupa-arm-back">
                  <path class="cat-limb cat-limb-back" d="M37 52 Q29 60 30 70" />
''',
        '''                <g class="pupa-arm pupa-arm-back">
                  <path class="cat-limb-outline" d="M37 52 Q29 60 30 70" />
                  <path class="cat-limb cat-limb-back" d="M37 52 Q29 60 30 70" />
''',
    ),
    # The arm that goes out to the side while she is carried.
    (
        '''                  <path class="cat-limb cat-limb-arm cat-limb-slim" d="M36 52 Q24 52 15 46" />
''',
        '''                  <path class="cat-limb-outline cat-limb-outline-slim" d="M36 52 Q24 52 15 46" />
                  <path class="cat-limb cat-limb-arm cat-limb-slim" d="M36 52 Q24 52 15 46" />
''',
    ),
    # The paw that comes up over her face while she is carried.
    (
        '''                    <path class="cat-limb cat-limb-arm" d="M62 48 Q70 38 62 29" />
''',
        '''                    <path class="cat-limb-outline" d="M62 48 Q70 38 62 29" />
                    <path class="cat-limb cat-limb-arm" d="M62 48 Q70 38 62 29" />
''',
    ),
    # The tail of the loaf -- the shape she sleeps in.
    (
        '''                <g class="pupa-loaf-tail">
                  <path class="cat-tail-stem" d="M22 102 C 24 113 38 117 55 113 C 65 110 67 103 61 100 C 59 98.8 57 99.6 56 101.4" />
''',
        '''                <g class="pupa-loaf-tail">
                  <path class="cat-tail-outline" d="M22 102 C 24 113 38 117 55 113 C 65 110 67 103 61 100 C 59 98.8 57 99.6 56 101.4" />
                  <path class="cat-tail-stem" d="M22 102 C 24 113 38 117 55 113 C 65 110 67 103 61 100 C 59 98.8 57 99.6 56 101.4" />
''',
    ),
)

# ----------------------------------------------------------------------
# styles.css: one colour for the limbs and the tail, and the outlines.
# ----------------------------------------------------------------------

CSS_EDITS: tuple[tuple[str, str], ...] = (
    (
        """.cat-limb-back { stroke: var(--cat-fur-dark); }
.cat-limb-arm { stroke: var(--cat-fur); }
.cat-foot { fill: var(--cat-fur); }
.cat-paw-pad { fill: var(--cat-fur); }
.cat-paw-back { fill: var(--cat-fur-dark); }
""",
        """/* Her legs, her arms and her tail are all in the same fur.  The far
 * ones used to be a shade darker, which made half the cat look like a
 * different animal -- and a limb in the colour of the body has no edge
 * where it comes out of it, so each of them is given an outline.  The
 * outline of a stroked shape is a second, wider stroke underneath it. */
.cat-limb-back { stroke: var(--cat-fur); }
.cat-limb-arm { stroke: var(--cat-fur); }
.cat-limb-outline {
  fill: none;
  stroke: var(--cat-line);
  stroke-width: 11;
  stroke-linecap: round;
}
.cat-foot { fill: var(--cat-fur); }
.cat-paw-pad { fill: var(--cat-fur); }
.cat-paw-back {
  fill: var(--cat-fur);
  stroke: var(--cat-line);
  stroke-width: .9;
}
""",
    ),
    (
        """.cat-tail-stem {
  fill: none;
  stroke: var(--cat-fur-dark);
  stroke-width: 8;
  stroke-linecap: round;
}
.cat-tail-tip { fill: var(--cat-fur); }
""",
        """.cat-tail-stem {
  fill: none;
  stroke: var(--cat-fur);
  stroke-width: 8;
  stroke-linecap: round;
}
.cat-tail-outline {
  fill: none;
  stroke: var(--cat-line);
  stroke-width: 10;
  stroke-linecap: round;
}
.cat-tail-tip {
  fill: var(--cat-fur);
  stroke: var(--cat-line);
  stroke-width: .9;
}
""",
    ),
    (
        """/* The paw that comes up over her face is in front of her face, so it
 * is drawn in the darker fur.  A paw in the colour of the face is not
 * a paw over the face -- it is a face. */
.pupa-carried-paw-face .cat-paw-pad {
  fill: var(--cat-fur-dark);
  stroke: var(--cat-line);
  stroke-width: .9;
}
""",
        """/* The paw that comes up over her face is in front of her face, so it
 * needs an edge of its own -- a paw in the colour of the face is not a
 * paw over the face, it is a face.  The edge is the line, not a darker
 * fur: she is one colour now. */
.pupa-carried-paw-face .cat-paw-pad {
  fill: var(--cat-fur);
  stroke: var(--cat-line);
  stroke-width: .9;
}
""",
    ),
    (
        """.pupa-carried-paw-up .cat-limb { stroke: var(--cat-fur-dark); }
""",
        """.pupa-carried-paw-up .cat-limb { stroke: var(--cat-fur); }
""",
    ),
    (
        """.cat-limb-slim { stroke-width: 7; }
""",
        """.cat-limb-slim { stroke-width: 7; }
/* The outline of a slim limb is slim too. */
.cat-limb-outline-slim { stroke-width: 9; }
""",
    ),
)


def patch(text: str, edits: tuple[tuple[str, str], ...], label: str) -> str:
    """Put the changes into one file."""

    if MARKER in text:
        return text  # already done
    for old, new in edits:
        if old not in text:
            raise SystemExit(
                f"{label} does not contain what was expected:\n{old[:160]}"
            )
        text = text.replace(old, new, 1)
    return text


def main() -> int:
    for name, edits in (("index.html", HTML_EDITS), ("styles.css", CSS_EDITS)):
        path = WEB / name
        raw = path.read_bytes().decode("utf-8")
        text = raw.replace("\r\n", "\n")
        patched = patch(text, edits, name)
        if patched == text:
            print("already done:", name)
            continue
        # The file is CRLF, and it stays CRLF.
        path.write_bytes(patched.replace("\n", "\r\n").encode("utf-8"))
        print("patched", name)
    return 0


if __name__ == "__main__":
    sys.exit(main())
