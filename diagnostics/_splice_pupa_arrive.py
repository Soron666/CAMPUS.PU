"""Let PUPA finish what she was asked to do when she arrives.

Two things were wrong with the end of a walk:

1.  The walk was made of straight pieces, and the piece that was left
    over at the end was never waited for.  A walk of one piece --
    which is what happens when she goes from where she is to the
    answer -- never told anybody that it was over.  So she arrived,
    and the pointer was never raised, because raising it was the
    thing that was waiting to be told.

2.  While she was walking she turned to face the way she was going,
    which is right.  When she arrived she was still facing that way,
    and if the answer was on her other side she stood next to it
    looking away from it.

So the walk now says when it is over, and she turns to face the
answer once she is there.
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

# The last piece of the walk is waited for like any other.
js = swap(
    js,
    """        var p = points[index++];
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
""",
    """        var p = points[index++];
        var secs = self.step(p.x, p.y, seconds);
        if (!secs) {
          // A step of nothing is a walk that never happens: she is
          // already where she was told to go.  There is nothing to
          // wait for, but whatever asked her to come still has to be
          // told.
          if (index >= points.length) {
            self.note = self.note + "; she was already there";
            self.writeNote();
            if (done) done();
          } else {
            self.moveTimer = setTimeout(next, 60);
          }
          return;
        }
        // Every piece of the walk is waited for, the last one as
        // well.  Without this a walk of a single piece never ends,
        // and whatever was waiting for her to arrive never hears
        // about it.
        self.moveTimer = setTimeout(next, secs * 1000);
      }
""",
    "the end of a walk",
)

# She turns to face the answer when she gets there.
js = swap(
    js,
    """      var targetX;
      var targetY;
      if (side && L[side]) {
        var lane = L[side];
        // She stands beside the top of the answer, so the pointer
        // aims at its first line.
        var aim = Math.max(lane.y0, Math.min(lane.y1, rect.top + 6));
        targetX = lane.x;
        targetY = aim - this.pawY;
        this.face(side === "right" ? "left" : "right");
      } else if (L.floor) {
        // No room beside the column: she stands on the floor under
        // the answer and points up at it.
        targetX = Math.max(L.floor.x0, Math.min(L.floor.x1, rect.left - 10));
        targetY = L.floor.y;
        this.face("right");
        this.note = "on the floor at " + Math.round(targetX)
          + ", the answer starts at " + Math.round(rect.left);
      } else {
""",
    """      var targetX;
      var targetY;
      // Which way she will be looking when she gets there.  While
      // she is walking she faces the way she is going; when she
      // arrives she faces the answer.
      var faceTo = "right";
      if (side && L[side]) {
        var lane = L[side];
        // She stands beside the top of the answer, so the pointer
        // aims at its first line.
        var aim = Math.max(lane.y0, Math.min(lane.y1, rect.top + 6));
        targetX = lane.x;
        targetY = aim - this.pawY;
        faceTo = side === "right" ? "left" : "right";
        this.face(faceTo);
      } else if (L.floor) {
        // No room beside the column: she stands on the floor under
        // the answer and points up at it.
        targetX = Math.max(L.floor.x0, Math.min(L.floor.x1, rect.left - 10));
        targetY = L.floor.y;
        faceTo = "right";
        this.face(faceTo);
        this.note = "on the floor at " + Math.round(targetX)
          + ", the answer starts at " + Math.round(rect.left);
      } else {
""",
    "the target of pointAt",
)

js = swap(
    js,
    """      return this.walkTo(targetX, targetY, null, function () {
        self.setState("pointing");
        self.aim();
""",
    """      return this.walkTo(targetX, targetY, null, function () {
        // She is there now, so she turns to face the answer.
        self.face(faceTo);
        self.setState("pointing");
        self.aim();
""",
    "the end of pointing",
)

write(JS, js, bom)
print("app.js: PUPA finishes the walk she was sent on")
