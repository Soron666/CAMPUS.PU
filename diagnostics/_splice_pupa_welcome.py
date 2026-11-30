"""Two small fixes to the greeting outfit.

  * the bow was drawn in the same orange as the collar, so it was
    invisible: a bow tie wants to be seen against the collar, so it is
    the deep blue of the header now;
  * and the pom-pom on the party hat was floating above the hat,
    because a quadratic curve does not reach its control point: the
    hat's tip is at y=5, so the pom has to sit there.
"""

from __future__ import annotations

import pathlib

WEB = pathlib.Path(__file__).resolve().parent.parent / "campus_pu" / "api" / "web"


def patch(name: str, old: str, new: str, marker: str) -> bool:
    path = WEB / name
    text = path.read_bytes().decode("utf-8")
    crlf = "\r\n" in text
    work = text.replace("\r\n", "\n")
    if marker in work:
        print("  already done:", name, marker)
        return False
    if work.count(old) != 1:
        print("  FAILED:", name, "the anchor was found", work.count(old), "times")
        return False
    work = work.replace(old, new)
    if crlf:
        work = work.replace("\n", "\r\n")
    path.write_bytes(work.encode("utf-8"))
    print("  patched:", name, marker)
    return True


CSS_OLD = """.cat-bow-left, .cat-bow-right, .cat-bow-knot { fill: var(--brand-orange); }"""

CSS_NEW = """/* The bow is the deep blue of the header, not the orange of the
 * collar: a bow in the colour of the collar is a bow you cannot see. */
.cat-bow-left, .cat-bow-right { fill: var(--accent); }
.cat-bow-knot { fill: var(--accent-text); }"""

HTML_OLD = """                    <circle class="cat-party-pom" cx="50" cy="-4" r="3.2" />"""

HTML_NEW = """                    <circle class="cat-party-pom" cx="50" cy="4.5" r="3.4" />"""


def main() -> int:
    made = 0
    made += patch("styles.css", CSS_OLD, CSS_NEW, "pupa-welcome-1")
    made += patch("index.html", HTML_OLD, HTML_NEW, "pupa-welcome-2")
    print("patches made:", made)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
