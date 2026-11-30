"""Let the browser say what PUPA is doing.

The cat was not walking to the answer and neither the screen nor the
console said why.  Rather than guess, she now writes a short note
about herself into a data attribute on her own button: where she is,
which lanes she is allowed to walk on, what she is doing, and what she
decided when she was asked to point at something.

It costs one attribute and it turns a guessing game into a reading.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
JS = ROOT / "campus_pu" / "api" / "web" / "app.js"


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

# A place to keep the note.
js = swap(
    js,
    """    state: "idle",
    walking: false,
""",
    """    state: "idle",
    walking: false,
    // What she last decided, and why.  It is written into a data
    // attribute on her button, so that anybody looking at the page
    // can see it without reading the script.
    note: "",
""",
    "the note",
)

# Write the note down every time she is put somewhere.
js = swap(
    js,
    """    place: function () {
      if (!el.pupa) return;
      el.pupa.style.left = Math.round(this.x) + "px";
      el.pupa.style.top = Math.round(this.y) + "px";
      this.positionBubble();
    },
""",
    """    place: function () {
      if (!el.pupa) return;
      el.pupa.style.left = Math.round(this.x) + "px";
      el.pupa.style.top = Math.round(this.y) + "px";
      this.positionBubble();
      this.writeNote();
    },

    // What she is doing, in one line, where the browser can be asked
    // for it.  It is the quickest way to find out why a cat is not
    // doing what she was told to do.
    writeNote: function () {
      if (!el.pupa) return;
      var L = this.lanes;
      var note = {
        state: this.state,
        x: Math.round(this.x),
        y: Math.round(this.y),
        floor: L.floor
          ? [Math.round(L.floor.x0), Math.round(L.floor.x1), Math.round(L.floor.y)]
          : null,
        left: L.left ? Math.round(L.left.x) : null,
        right: L.right ? Math.round(L.right.x) : null,
        pointing: !!this.pointing,
        walking: this.walking,
        why: this.note
      };
      try {
        el.pupa.setAttribute("data-pupa", JSON.stringify(note));
      } catch (e) { /* an old browser, never mind */ }
    },
""",
    "place",
)

# Say what she decided when she is asked to point.
js = swap(
    js,
    """    pointAt: function (node) {
      if (!el.pupa || !node) return 0;
      var L = this.lanes;
      var rect = node.getBoundingClientRect();
      if (!rect.width && !rect.height) return 0;
""",
    """    pointAt: function (node) {
      if (!el.pupa || !node) { this.note = "nothing to point at"; return 0; }
      var L = this.lanes;
      var rect = node.getBoundingClientRect();
      if (!rect.width && !rect.height) {
        this.note = "the answer has no size";
        this.writeNote();
        return 0;
      }
""",
    "the start of pointAt",
)

js = swap(
    js,
    """      } else if (L.floor) {
        // No room beside the column: she stands on the floor under
        // the answer and points up at it.
        targetX = Math.max(L.floor.x0, Math.min(L.floor.x1, rect.left - 10));
        targetY = L.floor.y;
        this.face("right");
      } else {
        return 0;
      }
""",
    """      } else if (L.floor) {
        // No room beside the column: she stands on the floor under
        // the answer and points up at it.
        targetX = Math.max(L.floor.x0, Math.min(L.floor.x1, rect.left - 10));
        targetY = L.floor.y;
        this.face("right");
        this.note = "on the floor at " + Math.round(targetX)
          + ", the answer starts at " + Math.round(rect.left);
      } else {
        this.note = "there is no floor and no margin to walk on";
        this.writeNote();
        return 0;
      }
""",
    "the floor branch of pointAt",
)

js = swap(
    js,
    """      this.pointing = node;
      var self = this;
      return this.walkTo(targetX, targetY, null, function () {
""",
    """      this.pointing = node;
      var self = this;
      this.note = this.note + "; walking from " + Math.round(this.x)
        + " to " + Math.round(targetX);
      this.writeNote();
      return this.walkTo(targetX, targetY, null, function () {
""",
    "the walk in pointAt",
)

js = swap(
    js,
    """      this.pointing = node;
""",
    """      this.pointing = node;
""",
    "the side branch of pointAt",
)

# The walk has to say where it is going, and the end of it has to say
# that she has arrived.
js = swap(
    js,
    """      var self = this;
      var index = 0;
      function next() {
        if (index >= points.length) {
          if (self.moveTimer) clearTimeout(self.moveTimer);
          self.walking = false;
          if (done) {
            done();
          } else {
            self.moveTimer = setTimeout(function () { self.setState("idle"); }, 220);
          }
          return;
        }
        var p = points[index++];
        var secs = self.step(p.x, p.y, seconds);
        if (index < points.length) setTimeout(next, secs * 1000);
      }
      next();
""",
    """      var self = this;
      var index = 0;
      function next() {
        if (index >= points.length) {
          if (self.moveTimer) clearTimeout(self.moveTimer);
          self.walking = false;
          if (done) {
            done();
          } else {
            self.moveTimer = setTimeout(function () { self.setState("idle"); }, 220);
          }
          return;
        }
        var p = points[index++];
        var secs = self.step(p.x, p.y, seconds);
        // A step of nothing is a walk that never happens: if she is
        // already where she was told to go, she is simply not going
        // anywhere, and the pointer still has to be raised.
        if (index < points.length) {
          self.moveTimer = setTimeout(next, secs * 1000);
        } else if (!secs) {
          self.note = self.note + "; she was already there";
          self.writeNote();
          if (done) done();
        }
      }
      next();
""",
    "the end of a walk",
)

write(JS, js, bom)
print("app.js: PUPA says what she is doing")
