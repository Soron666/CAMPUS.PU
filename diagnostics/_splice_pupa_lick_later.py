"""Let her finish pointing before she says thank you.

She had arrived at the answer, raised her paw and was pointing at it
-- and then the cat habit of cleaning her paw afterwards came along
and took the pointer away.  A cat that is pointing at the answer is
busy with the answer, so the thank you waits until she has finished
pointing.

The pointer was also only up for eleven seconds, which is long enough
to miss if you were looking at something else.  It is up for twenty
now.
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

js = swap(
    js,
    """    walkToken: 0,
""",
    """    walkToken: 0,
    // A thank you that is waiting for her to stop pointing.
    lickLater: false,
""",
    "the lick flag",
)

js = swap(
    js,
    """        if (self.pointTimer) clearTimeout(self.pointTimer);
        self.pointTimer = setTimeout(function () {
          self.pointTimer = null;
          self.unpoint();
          if (self.state === "pointing") self.setState("idle");
        }, 11000);
""",
    """        if (self.pointTimer) clearTimeout(self.pointTimer);
        self.pointTimer = setTimeout(function () {
          self.pointTimer = null;
          self.unpoint();
          if (self.state === "pointing") self.setState("idle");
          // The thank she was going to say waits until she has
          // finished pointing.
          if (self.lickLater) {
            self.lickLater = false;
            self.lick(2600);
          }
        }, 20000);
""",
    "the end of pointing",
)

js = swap(
    js,
    """      setTimeout(function () {
        if (pupa.pointing) {
          // She is still showing you where the answer is; she will
          // clean her paw when she has finished pointing.
          setTimeout(function () { pupa.lick(2600); }, 12000);
          return;
        }
        pupa.lick(2600);
      }, 3800);
""",
    """      pupa.lickLater = true;
      setTimeout(function () {
        if (pupa.pointing) {
          // She is showing you where the answer is.  She cleans her
          // paw when she has finished pointing.
          return;
        }
        pupa.lickLater = false;
        pupa.lick(2600);
      }, 3800);
""",
    "the lick after the answer",
)

write(JS, js, bom)
print("app.js: she finishes pointing before she says thank you")
