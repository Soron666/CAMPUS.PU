"""PUPA starts where she belongs.

She was standing at the left edge of the window, over the sidebar, and
the conversation list was painted through her.  Two things had to be
true for that, and neither of them was ever meant to be true.

**She started at the CSS default** -- ``left: 16px`` -- which is inside
the sidebar.  The script put her on her floor a moment later, but the
CSS *transitioned* her there, and a transition that takes two seconds
is two seconds of a cat walking through the text.

**And the first placement was animated.**  A cat that has just walked
into a room is already standing where it belongs; sliding her across
the sidebar to get there is not a walk, it is a glitch.

So the first placement is now made without a transition, and the CSS
default is inside the main column so that even the frame before the
script runs has her out of the sidebar.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
JS = ROOT / "campus_pu" / "api" / "web" / "app.js"
CSS = ROOT / "campus_pu" / "api" / "web" / "styles.css"


def read(path: Path) -> tuple[str, bool]:
    raw = path.read_bytes()
    bom = raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8-sig" if bom else "utf-8")
    return text.replace("\r\n", "\n"), bom


def write(path: Path, text: str, bom: bool) -> None:
    out = text.replace("\n", "\r\n").encode("utf-8")
    if bom:
        out = b"\xef\xbb\xbf" + out
    path.write_bytes(out)


def swap(text: str, old: str, new: str, label: str) -> str:
    if old not in text:
        if new in text:
            return text
        raise SystemExit("could not find " + label)
    return text.replace(old, new, 1)


js, bom = read(JS)
css, css_bom = read(CSS)

js = swap(
    js,
    """      this.place();
      this.say("Hi, I'm PUPA. Ask me anything about the university.", 5200);
""",
    """      // The first placement is not a walk.  She is already standing
      // where she belongs, and transitioning her there would have her
      // sliding across the sidebar -- through the conversation list --
      // for two seconds after every page load.
      el.pupa.style.transition = "none";
      this.place();
      window.requestAnimationFrame(function () {
        el.pupa.style.transition = "";
      });
      this.say("Hi, I'm PUPA. Ask me anything about the university.", 5200);
""",
    "the first placement of PUPA",
)

css = swap(
    css,
    """  position: absolute;
  left: 16px;
  top: 60%;
""",
    """  position: absolute;
  /* Where she stands before the script has measured the page.  It is
   * inside the main column on purpose: the sidebar's conversation list
   * is text, and a cat must not stand on it. */
  left: 266px;
  top: 60%;
""",
    "the default place of PUPA",
)

write(JS, js, bom)
write(CSS, css, css_bom)
print("PUPA starts in the main column, not on the sidebar")
