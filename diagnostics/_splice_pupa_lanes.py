"""PUPA has to find her feet again when the room moves.

She was measured once, when she arrived, and the lanes were the lanes
she was standing on.  Then the page carried on without her: the welcome
screen was drawn, the student's own chips were added, an answer arrived
and the conversation grew -- and every one of those moved the floor.

A floor that has moved is a floor she is no longer standing on.  She
was left 29px below her own band, with her feet on the command chips,
and she stayed there because nothing told her the room had changed.

So there are two fixes and they are the same fix:

* a **walk measures the room first** -- the lanes are read again at the
  start of every walk, so she never walks to a place that has moved;
* a **watcher tells her when the room moves** -- a ResizeObserver on
  the floor and the thread, so a layout that changes while she is
  standing still puts her back on her band.

The re-placement is instant.  A cat that is picked up and put down is
not animated across the room: she is simply standing where she belongs
when the animation frame ends.
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
JS = ROOT / "campus_pu" / "api" / "web" / "app.js"

WALK_OLD = """      this.walking = false;
      var target = this.onLane(x, y === undefined ? this.y : y)"""

WALK_NEW = """      this.walking = false;
      // The room may have moved since she was last measured -- a
      // message arrived, the page grew -- so the lanes are read again
      // before she is told where to go.  Walking to a place that has
      // moved is how a cat ends up standing on a sentence.
      this.layout();
      var target = this.onLane(x, y === undefined ? this.y : y)"""

INIT_OLD = """      window.addEventListener("resize", function () { self.layout(); self.place(); });"""

INIT_NEW = """      window.addEventListener("resize", function () { self.layout(); self.place(); });
      // And the room moves without the window moving: the welcome
      // screen is drawn, the student's own chips are added, an answer
      // arrives and the conversation grows.  Each of those moves the
      // floor under her feet, so she is told about it and put back on
      // it.  A walk in progress is left alone: it measures the room
      // when it starts.
      if (window.ResizeObserver) {
        var watcher = new ResizeObserver(function () {
          if (self.walking) return;
          self.layout();
          // The move is instant: she is standing where she belongs
          // when the next frame is drawn, and not on her way there.
          el.pupa.style.transition = "none";
          self.place();
          window.requestAnimationFrame(function () {
            el.pupa.style.transition = "";
          });
        });
        if (el.pupaFloor) watcher.observe(el.pupaFloor);
        if (el.thread) watcher.observe(el.thread);
      }"""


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


js, bom = read(JS)

if "window.ResizeObserver" not in js:
    if WALK_OLD not in js:
        raise SystemExit("could not find the walk")
    js = js.replace(WALK_OLD, WALK_NEW, 1)
    if INIT_OLD not in js:
        raise SystemExit("could not find the resize handler")
    js = js.replace(INIT_OLD, INIT_NEW, 1)
    write(JS, js, bom)
    print("she measures the room again")
else:
    print("already there")
