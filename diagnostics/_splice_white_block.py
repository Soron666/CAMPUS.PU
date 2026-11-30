"""Take the white out of the band above the chat box.

The student said the white block above the chat box was still there.
The live suggestion had already been un-boxed, and the server was
already serving the new stylesheet, so the block was something else.
Two things sit in that band and both of them were white:

  * **PUPA's speech bubble** -- a white rounded card with a border and a
    shadow, floating over the white page directly above the chat box.
    It was the only *card* there: a shape with edges, a border and a
    shadow, which is exactly what a person calls a block.  It is now
    plain words with a soft shadow under them, so they can still be
    read where she walks over her own text, and there is no card left
    to point at, so the tail is gone too.

  * **The command row** -- a line of white pills, edge to edge, right
    above the input.  A row of white pills on a white page reads as one
    white strip.  The chips are now the same soft blue as the welcome
    badges: still obviously buttons, never a white block.

Everything else in that band was already transparent: the live
suggestion strip, the capability chips, the welcome badges.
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


BUBBLE_OLD = """.pupa-bubble {
  position: absolute;
  left: 0;
  top: 0;
  max-width: 260px;
  padding: 8px 12px;
  border-radius: 14px;
  background: var(--bg-raised);
  border: 1px solid var(--border);
  box-shadow: var(--shadow);
  color: var(--text);
  font-size: 12.5px;
  line-height: 1.45;
  opacity: 0;
  pointer-events: none;
  transition: opacity .18s ease, left .28s ease, top .28s ease;
  z-index: 6;
}
.pupa-bubble.on { opacity: 1; }
.pupa-bubble::after {
  content: "";
  position: absolute;
  left: var(--tail-x, 50%);
  bottom: -6px;
  transform: translateX(-50%);
  width: 0; height: 0;
  border-left: 6px solid transparent;
  border-right: 6px solid transparent;
  border-top: 6px solid var(--bg-raised);
}"""

BUBBLE_NEW = """.pupa-bubble {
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

PALETTE_OLD = """.palette-chip {
  flex: 0 0 auto;
  border: 1px solid var(--border);
  background: var(--bg-raised);
  color: var(--text);
  border-radius: 999px;
  padding: 5px 12px;
  font-size: 12px;
  line-height: 1.4;
  cursor: pointer;
  transition: border-color .14s, transform .12s, background .14s;
}"""

PALETTE_NEW = """/* The commands sit directly above the chat box, so they are not a row
 * of white pills: a line of white cards, edge to edge, on a white
 * page reads as one white strip.  The tint is the same blue as the
 * welcome badges, so the row is still obviously a row of buttons. */
.palette-chip {
  flex: 0 0 auto;
  border: 1px solid color-mix(in srgb, var(--accent) 20%, transparent);
  background: color-mix(in srgb, var(--accent) 9%, var(--bg));
  color: var(--text);
  border-radius: 999px;
  padding: 5px 12px;
  font-size: 12px;
  line-height: 1.4;
  cursor: pointer;
  transition: border-color .14s, transform .12s, background .14s;
}"""


def main() -> int:
    made = 0
    made += patch("styles.css", BUBBLE_OLD, BUBBLE_NEW, "pupa-bubble-no-card")
    made += patch("styles.css", PALETTE_OLD, PALETTE_NEW, "palette-chip-tinted")
    print("patches made:", made)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
