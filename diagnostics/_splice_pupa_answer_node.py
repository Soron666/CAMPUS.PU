"""Let PUPA point at the answer she was actually given.

The answer is painted onto the page as it streams in, at most once
every sixtieth of a second.  When the last word arrives, `finish()`
writes the finished answer over the top of it -- but the repaint that
was waiting to happen was still queued, and it went off afterwards and
put the streamed text back, with the blinking caret and all.

The node PUPA had been given to point at went with it.  A node that is
no longer in the page measures nothing at all, so she looked at it,
found no size, and quietly did not point at anything.

So the waiting repaint is thrown away when the answer is finished, and
the node to point at is looked up at the moment she points rather than
a moment before.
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

# Keep hold of the repaint that is waiting to happen.
js = swap(
    js,
    """    var rendered = "";
    var pending = false;
    var lastPaint = 0;
    function paint() {
      pending = false;
      lastPaint = Date.now();
      body.innerHTML = renderAnswer(rendered) + '<span class="caret"></span>';
      scrollToEnd();
    }
""",
    """    var rendered = "";
    var pending = false;
    var lastPaint = 0;
    // The repaint that is waiting to happen, and the frame it is
    // waiting for.  When the answer is finished they are both
    // thrown away -- see finish() below.
    var paintTimer = null;
    var paintFrame = null;
    function paint() {
      pending = false;
      paintFrame = null;
      lastPaint = Date.now();
      body.innerHTML = renderAnswer(rendered) + '<span class="caret"></span>';
      scrollToEnd();
    }
""",
    "the paint function",
)

js = swap(
    js,
    """    function schedule() {
      if (pending) return;
      pending = true;
      var wait = Math.max(0, 60 - (Date.now() - lastPaint));
      setTimeout(function () { requestAnimationFrame(paint); }, wait);
    }
""",
    """    function schedule() {
      if (pending) return;
      pending = true;
      var wait = Math.max(0, 60 - (Date.now() - lastPaint));
      paintTimer = setTimeout(function () {
        paintTimer = null;
        paintFrame = requestAnimationFrame(paint);
      }, wait);
    }
""",
    "the schedule function",
)

# The answer is finished: nothing may repaint over it.
js = swap(
    js,
    """    function finish(answer) {
      state.weak = {};
""",
    """    function finish(answer) {
      // A repaint that was waiting to happen is thrown away.  The
      // answer is finished, and a late repaint would put the
      // streamed text back over it -- and would take away the node
      // that PUPA is about to point at, because a node that is no
      // longer in the page measures nothing at all.
      if (paintTimer) {
        clearTimeout(paintTimer);
        paintTimer = null;
      }
      if (paintFrame) {
        cancelAnimationFrame(paintFrame);
        paintFrame = null;
      }
      pending = false;
      state.weak = {};
""",
    "the start of finish",
)

# Look the answer up at the moment she points at it.
js = swap(
    js,
    """      var answerNode = body.firstElementChild || body;
      if (answerNode) {
        setTimeout(function () { pupa.pointAt(answerNode); }, 180);
      }
""",
    """      setTimeout(function () {
        // The node is looked up now, not now-and-a-moment-ago, so
        // that it is the answer that is on the screen and not the
        // one that was there a moment ago.
        var answerNode = body.firstElementChild || body;
        if (answerNode) pupa.pointAt(answerNode);
      }, 180);
""",
    "the end of an answer",
)

# If she is standing right under the answer, the nearest point on it
# is her own paw, and a pointer of no length points at nothing.  She
# points at the corner of the answer instead.
js = swap(
    js,
    """      var length = Math.sqrt(dx * dx + dy * dy);
      if (length < 14) return;
""",
    """      var length = Math.sqrt(dx * dx + dy * dy);
      if (length < 14) {
        // She is standing right under the answer, so the nearest
        // point on it is her own paw.  She points at the corner of
        // the answer instead: the tip stops there, and it never
        // lies across the words.
        var corners = [
          { x: rect.left, y: top },
          { x: rect.right, y: top },
          { x: rect.left, y: bottom },
          { x: rect.right, y: bottom }
        ];
        var best = null;
        for (var i = 0; i < corners.length; i++) {
          var cx = corners[i].x - pawX;
          var cy = corners[i].y - pawY;
          var d = Math.sqrt(cx * cx + cy * cy);
          if (!best || d < best.d) best = { x: corners[i].x, y: corners[i].y, d: d };
        }
        tx = best.x;
        ty = best.y;
        dx = tx - pawX;
        dy = ty - pawY;
        length = Math.sqrt(dx * dx + dy * dy);
      }
      if (length < 8) return;
""",
    "the length of the pointer",
)

write(JS, js, bom)
print("app.js: PUPA points at the answer that is really there")
