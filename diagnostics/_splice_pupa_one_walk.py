"""One walk at a time.

She was walking to the answer, arriving, raising her paw -- and then
going back to standing up, because a walk she had started a moment
earlier finished afterwards and said so.  Two walks were running at
once: the one to the answer and the one she had gone off on by
herself, and the one that finished last had the last word.

So a walk now stops any walk that was already going, and a walk that
has been stopped does not get to finish.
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

# A number that says which walk is the current one.
js = swap(
    js,
    """    state: "idle",
    walking: false,
""",
    """    state: "idle",
    walking: false,
    // Which walk is the current one.  A walk that has been stopped
    // does not get to finish: it finds that the number has moved on.
    walkToken: 0,
""",
    "the walk token",
)

js = swap(
    js,
    """    walkTo: function (x, y, seconds, done) {
      if (!el.pupa) return 0;
      var target = this.onLane(x, y === undefined ? this.y : y)
""",
    """    walkTo: function (x, y, seconds, done) {
      if (!el.pupa) return 0;
      // One walk at a time.  If she is already on her way somewhere,
      // that walk is stopped here: two walks at once fight over the
      // same feet, and the one that finished last would have the
      // last word -- so she would arrive at the answer and then
      // stroll off again.
      this.walkToken += 1;
      var token = this.walkToken;
      if (this.moveTimer) {
        clearTimeout(this.moveTimer);
        this.moveTimer = null;
      }
      this.walking = false;
      var target = this.onLane(x, y === undefined ? this.y : y)
""",
    "the start of a walk",
)

js = swap(
    js,
    """      function next() {
        if (index >= points.length) {
""",
    """      function next() {
        // A walk that has been stopped stops here.
        if (token !== self.walkToken) return;
        if (index >= points.length) {
""",
    "the end of a walk",
)

write(JS, js, bom)
print("app.js: one walk at a time")
