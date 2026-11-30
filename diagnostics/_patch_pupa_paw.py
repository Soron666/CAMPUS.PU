"""Make the paw over her face readable, and let her eyes follow further.

Two things the first look at the new pose showed:

* the paw that comes up over her face was drawn in the colour of the
  face, so a paw over the face looked like a face -- it is now the
  darker fur, which is what a paw in front of a face looks like;
* her eyes stopped following the mouse a long way off, so a student
  moving the mouse across a wide window could not see her watching.
  The reach is longer now.
"""

from __future__ import annotations

import pathlib

ROOT = pathlib.Path(r"C:\Users\Rasel-HR\.minimax-agent\projects\campus-pu")
WEB = ROOT / "campus_pu" / "api" / "web"

CSS_EDITS: list[tuple[str, str]] = [
    (
        """.pupa-carried-arm-out { transform-origin: 37px 53px; }
.pupa-carried-paw-up { transform-origin: 63px 47px; }
""",
        """.pupa-carried-arm-out { transform-origin: 37px 53px; }
.pupa-carried-paw-up { transform-origin: 63px 47px; }

/* The paw that comes up over her face is in front of her face, so it
 * is drawn in the darker fur.  A paw in the colour of the face is not
 * a paw over the face -- it is a face. */
.pupa-carried-paw-face .cat-paw-pad { fill: var(--cat-fur-dark); }
.pupa-carried-paw-face .cat-toe { stroke: var(--cat-fur); opacity: .9; }
.pupa-carried-paw-up .cat-limb { stroke: var(--cat-fur-dark); }
""",
    ),
]

JS_EDITS: list[tuple[str, str]] = [
    (
        """      var reach = Math.max(0, Math.min(1, 140 / distance));
""",
        """      var reach = Math.max(0, Math.min(1, 300 / distance));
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
    print(f"{path.name}: patched")
    return True


def main() -> int:
    ok = True
    ok &= patch(WEB / "styles.css", CSS_EDITS, "pupa-carried-paw-face .cat-paw-pad")
    ok &= patch(WEB / "app.js", JS_EDITS, "300 / distance")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
