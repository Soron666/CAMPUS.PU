"""Put the four-legged PUPA script into app.js.

The cat no longer moves freely across the screen: she walks on lanes of
her own -- the floor below the conversation and the margins beside it --
and she points at an answer when one arrives.  So the object that
drives her changed, the places she is told to go changed, and the end
of an answer now ends with her walking over to it.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
JS = ROOT / "campus_pu" / "api" / "web" / "app.js"
NEW = ROOT / "diagnostics" / "_pupa_js.txt"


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
    # The script can be run again after the cat has changed, so a swap
    # that is already in the file is left alone rather than complained
    # about.
    if old not in text:
        if new in text:
            return text
        raise SystemExit("could not find " + label)
    return text.replace(old, new, 1)


js, bom = read(JS)
new = NEW.read_text(encoding="utf-8").replace("\r\n", "\n")

# ── the pupa object ─────────────────────────────────────────────

start = js.find("  // ── PUPA ───────────────────────────────────────────────────")
end = js.find("  // Which job PUPA is doing.")
if start < 0 or end < 0:
    raise SystemExit("could not find the pupa object")
js = js[:start] + new + js[end:]

# ── the elements she needs ──────────────────────────────────────

js = swap(
    js,
    '    pupaBadge: document.getElementById("pupaBadge"),\n',
    '    pupaBadge: document.getElementById("pupaBadge"),\n'
    '    pupaFloor: document.getElementById("pupaFloor"),\n'
    '    pupaPointer: document.getElementById("pupaPointer"),\n'
    '    main: document.querySelector(".main"),\n',
    "the pupa elements",
)

# ── the places she is told to go ────────────────────────────────

# "come here": she comes to the middle of her floor.
js = swap(
    js,
    """    if (act === "come") {
      pupa.walkTo(pupa.room() / 2, pupa.y);
""",
    """    if (act === "come") {
      var middle = pupa.centre();
      pupa.walkTo(middle.x, middle.y);
""",
    "the come act",
)

# "jump": a leap along the floor.  She jumps when she is told to, and
# never on her own.
js = swap(
    js,
    """    } else if (act === "jump") {
      pupa.hopTo(
        20 + Math.random() * Math.max(40, pupa.room() - 40),
        20 + Math.random() * Math.max(40, pupa.height() - 40),
        60
      );
""",
    """    } else if (act === "jump") {
      var jumpFloor = pupa.lanes.floor;
      if (jumpFloor) {
        pupa.hopTo(
          jumpFloor.x0 + Math.random() * Math.max(40, jumpFloor.x1 - jumpFloor.x0),
          jumpFloor.y,
          60
        );
      }
""",
    "the jump act",
)

# "run": a quick trot along the floor.
js = swap(
    js,
    """    } else if (act === "run") {
      pupa.walkTo(
        20 + Math.random() * Math.max(40, pupa.room() - 40),
        20 + Math.random() * Math.max(40, pupa.height() - 40),
        1.1
      );
""",
    """    } else if (act === "run") {
      var runFloor = pupa.lanes.floor;
      if (runFloor) {
        pupa.walkTo(
          runFloor.x0 + Math.random() * Math.max(40, runFloor.x1 - runFloor.x0),
          runFloor.y,
          1.1
        );
      }
""",
    "the run act",
)

# ── the end of an answer ────────────────────────────────────────

# When the answer is finished she walks over to it and points at it.
js = swap(
    js,
    """      touchConversation(question);
      scrollToEnd();
    }
  }
""",
    """      touchConversation(question);
      scrollToEnd();

      // PUPA comes to the answer and points at it.  She waits for the
      // thread to settle first, so that she measures where the answer
      // actually ended up rather than where it was a moment ago.
      var answerNode = body.firstElementChild || body;
      if (answerNode) {
        setTimeout(function () { pupa.pointAt(answerNode); }, 180);
      }
    }
  }
""",
    "the end of the answer",
)

write(JS, js, bom)
print("app.js: the four-legged cat script is in")
