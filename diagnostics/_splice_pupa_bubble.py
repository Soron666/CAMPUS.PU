"""PUPA gets her speech bubble back.

The bubble was taken away because it was **white**: a white card with a
border and a shadow, floating above the chat box, was the one shape in
that band with edges -- and so the one thing that looked dropped there
by accident.

So the bubble comes back as the colour of the page with the accent
mixed into it.  It reads as a bubble against the white, it is not the
one white thing on the page, and it has a tail again, because the tail
is the point of a bubble: it says which way the words are looking.

The tail points down at her when the bubble is above her and up at her
when there is no room above, so the script tells the bubble which side
of the cat it is on.
"""

from __future__ import annotations

import pathlib

WEB = pathlib.Path(__file__).resolve().parent.parent / "campus_pu" / "api" / "web"
CSS = WEB / "styles.css"
APP = WEB / "app.js"

CSS_MARKER = "color-mix(in srgb, var(--accent) 10%, var(--bg))"
APP_MARKER = 'bubble.classList.toggle("below"'

CSS_OLD = """.pupa-bubble {
  position: absolute;
  left: 0;
  top: 0;
  max-width: 260px;
  padding: 8px 12px;
  border-radius: 14px;
  /* No card.  A white bubble on a white page, floating above the chat
   * box, is a white block: the one shape in that band with edges, a
   * border and a shadow, and so the one thing that looked dropped
   * there by accident.  PUPA's words now stand on their own, with a
   * soft shadow under them so they can still be read where she walks
   * across her own text. */
  background: transparent;
  border: 0;
  box-shadow: none;
  color: var(--text);
  font-size: 12.5px;
  line-height: 1.45;
  opacity: 0;
  pointer-events: none;
  transition: opacity .18s ease, left .28s ease, top .28s ease;
  z-index: 6;
  text-shadow: 0 1px 2px rgba(16, 24, 40, .18), 0 0 10px rgba(255, 255, 255, .92);
}
.pupa-bubble.on { opacity: 1; }
/* There is no tail any more.  A tail is the point of a card, and there
 * is no card left for it to point at. */
.pupa-bubble::after { content: none; }
/* On the dark theme the words need a dark shadow, not a white one. */
html[data-theme="dark"] .pupa-bubble {
  text-shadow: 0 1px 3px rgba(0, 0, 0, .85), 0 0 10px rgba(16, 17, 20, .92);
}
@media (prefers-color-scheme: dark) {
  html:not([data-theme="light"]) .pupa-bubble {
    text-shadow: 0 1px 3px rgba(0, 0, 0, .85), 0 0 10px rgba(16, 17, 20, .92);
  }
}"""

CSS_NEW = """.pupa-bubble {
  position: absolute;
  left: 0;
  top: 0;
  max-width: 260px;
  padding: 8px 12px;
  border-radius: 14px;
  /* A bubble, and not a white block.  A white card with a border and a
   * shadow, floating above the chat box, was the one shape in that
   * band with edges, and so the one thing that looked dropped there by
   * accident.  So the bubble is the colour of the page with the accent
   * mixed into it: it reads as a bubble against the white, and it is
   * not the one white thing on the page. */
  background: color-mix(in srgb, var(--accent) 10%, var(--bg));
  border: 1px solid color-mix(in srgb, var(--accent) 26%, var(--bg));
  box-shadow: 0 6px 18px color-mix(in srgb, var(--accent) 16%, transparent);
  color: var(--text);
  font-size: 12.5px;
  line-height: 1.45;
  opacity: 0;
  pointer-events: none;
  transition: opacity .18s ease, left .28s ease, top .28s ease;
  z-index: 6;
}
.pupa-bubble.on { opacity: 1; }
/* The tail: the little triangle that points at her.  It is the point of
 * a bubble -- it says which way the words are looking -- and it is
 * drawn in the colour of the bubble so that it does not read as a
 * separate shape lying on the page. */
.pupa-bubble::after {
  content: "";
  position: absolute;
  left: var(--tail-x, 50%);
  bottom: -6px;
  width: 11px;
  height: 11px;
  margin-left: -5.5px;
  background: inherit;
  border-right: 1px solid color-mix(in srgb, var(--accent) 26%, var(--bg));
  border-bottom: 1px solid color-mix(in srgb, var(--accent) 26%, var(--bg));
  transform: rotate(45deg);
}
/* Below her, the tail points up.  The bubble goes under the cat when
 * there is no room above her, and a tail pointing the wrong way is a
 * tail pointing at nothing. */
.pupa-bubble.below::after {
  bottom: auto;
  top: -6px;
  transform: rotate(225deg);
}"""

APP_OLD = """      var above = catTop - height - 10;
      var top = above >= 6 ? above : catTop + catHeight + 10;"""
APP_NEW = """      var above = catTop - height - 10;
      // Which side of the cat the bubble is on: the tail points at her
      // either way, and a tail pointing the wrong way points at
      // nothing.
      bubble.classList.toggle("below", above < 6);
      var top = above >= 6 ? above : catTop + catHeight + 10;"""


def patch(path: pathlib.Path, old: str, new: str, marker: str, name: str) -> bool:
    """Make one change, once."""

    text = path.read_bytes().decode("utf-8")
    crlf = "\r\n" in text
    work = text.replace("\r\n", "\n")
    if marker in work:
        print("  already done:", name)
        return False
    if work.count(old) != 1:
        raise SystemExit(f"the {name} could not be found: the file has changed")
    work = work.replace(old, new)
    if crlf:
        work = work.replace("\n", "\r\n")
    path.write_bytes(work.encode("utf-8"))
    print("  patched:", name)
    return True


def main() -> int:
    made = 0
    made += patch(CSS, CSS_OLD, CSS_NEW, CSS_MARKER, "the bubble")
    made += patch(APP, APP_OLD, APP_NEW, APP_MARKER, "the bubble's tail")
    print(f"{made} change(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
