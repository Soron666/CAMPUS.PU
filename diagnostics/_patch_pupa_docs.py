"""Name the place she is looking in, and write the new things down.

The first end-to-end run said **"Looking in P1 and 1 other place"** --
P1 is the *citation mark* of the source, not the name of the place.  The
name of the place is the document of the source: "Your Google Calendar",
"Your WhatsApp messages".  So the bubble now says where she is looking.

The README and AGENTS.md are written at the same time, because a rule
that is not written down is a rule that gets broken by the next change.
"""

from __future__ import annotations

import pathlib

ROOT = pathlib.Path(r"C:\Users\Rasel-HR\.minimax-agent\projects\campus-pu")
WEB = ROOT / "campus_pu" / "api" / "web"

JS_EDITS: list[tuple[str, str]] = [
    (
        """    whereLooking: function () {
      var labels = [];
      (state.sources || []).forEach(function (src) {
        if (!src) return;
        var authority = (src.authority || "").toLowerCase();
        if (authority !== "personal") return;
        if (src.label && labels.indexOf(src.label) < 0) labels.push(src.label);
      });
      if (!labels.length) return "Looking in the university's documents\\u2026";
      var first = labels[0].replace(/^Your\\b/, "your");
      if (labels.length === 1) return "Looking in " + first + "\\u2026";
      return "Looking in " + first + " and " + (labels.length - 1) +
        " other place" + (labels.length === 2 ? "" : "s") + "\\u2026";
    },
""",
        """    whereLooking: function () {
      var names = [];
      (state.sources || []).forEach(function (src) {
        if (!src) return;
        var authority = (src.authority || "").toLowerCase();
        if (authority !== "personal") return;
        // The *label* of a personal source is the citation mark -- P1,
        // P2 -- and the name of the place is the document it came from:
        // "Your Google Calendar", "Your WhatsApp messages".  "Looking
        // in P1" would be the mark and not the place.
        var name = src.document || src.label || "";
        if (!name) return;
        name = name.replace(/^Your\\b/, "your");
        if (names.indexOf(name) < 0) names.push(name);
      });
      if (!names.length) return "Looking in the university's documents\\u2026";
      if (names.length === 1) return "Looking in " + names[0] + "\\u2026";
      if (names.length === 2) {
        return "Looking in " + names[0] + " and " + names[1] + "\\u2026";
      }
      return "Looking in " + names[0] + " and " + (names.length - 1) +
        " other places\\u2026";
    },
""",
    ),
]

README_EDITS: list[tuple[str, str]] = [
    (
        """* **She does not put a white card on the page.** Her speech is words,
""",
        """* **You can pet her.** Move the mouse over her and you are stroking her:
  a stroke is a short movement of the mouse, a few strokes together are a
  cat being petted, and she closes her eyes, leans into your hand and
  purrs, with hearts going up over her head. A finger on a screen is a
  drag and not a stroke, so touch is left for carrying her.
* **She says hello when you click her.** *Hello, I am PUPA. How can I help
  you?* -- the same line every time, because a cat that greets you
  differently each time is not greeting you.
* **She is carried the way a cat is carried.** Pick her up and she does
  not hang limply: one arm goes straight out to the side, the other paw
  comes up over her face, her head is cocked over towards the paw, and a
  hand is closed round her chest. Put her down and she shakes herself off.
* **She looks for things with a glass.** While she is searching she holds
  a magnifying glass in her paw and sweeps it about, and her eyes go with
  it -- and when the passages come back she tells you **where** she was
  looking: *"Looking in your Google Classroom..."*, not *"Reading 3
  passages"*.
* **Her eyes follow your mouse.** A cat watches the thing that is moving.
  The eyes slide a little towards the cursor, and less when it is far
  away; the whole head does not turn, because a head that turns with the
  mouse looks like a puppet.
* **She falls asleep when you leave.** Close the tab or switch to another
  one and she curls up; come back and she stretches and says *"I was
  dozing. Hello."*
* **She does not put a white card on the page.** Her speech is words,
""",
    ),
]

AGENTS_EDITS: list[tuple[str, str]] = [
    (
        """## Things that are known to be awkward
""",
        """109. **A cat that is carried is carried the way a cat is carried.** One
    arm straight out to the side, the other paw up over her face, the head
    cocked over towards the paw, and a hand closed round her chest. A cat
    held with its legs hanging and nothing else is a cat that is being
    carried by something that does not know what a cat is. The parts are
    drawn on her all the time and shown only while she is held -- the way
    the loaf is drawn and shown only while she sleeps -- and her ordinary
    arms are put away while she is carried, because a cat with three arms
    is a drawing and not a cat.
110. **The paw over her face must not be the colour of her face.** A paw
    in the colour of the face is not a paw over the face; it is a face. It
    is drawn in the darker fur so that it reads as a paw in front of the
    eye. And the cat has to be looked at **closely** to judge this: at 78
    pixels wide, a screenshot of the whole page cannot tell you whether
    her paw really is over her eye. `diagnostics/_zoom_pupa.py` takes the
    close shot.
111. **A hand is a hand and not a mitten.** A palm with fingers on it, and
    a wrist that goes off towards the edge of the page. The first version
    was a blob with a sausage stuck to it, and the sausage read as a
    sausage.
112. **A mouse over the cat is a hand on the cat.** A stroke is a short
    movement of the mouse, and a few strokes together are a cat being
    petted. A finger on a screen is a drag and not a stroke, so touch is
    left for carrying her. A cat that is being petted closes her eyes and
    purrs -- one that is being petted and still stands there with her
    eyes open has not noticed.
113. **The gaze moves the eyes and not the head.** The eyes sit in a group
    of their own, so that the gaze can be slid without touching the
    expression: an expression scales the eyes and the gaze moves them, and
    the two must not fight over one transform. The whole head is not
    turned, because a head that turns with the mouse looks like a puppet.
    The eyes move less when the mouse is far away -- you do not stare at
    something across the room.
114. **She says where she is looking and not how much she has read.**
    *"Looking in your Google Classroom..."* tells the student which of
    their own things she is about to open; *"Reading 3 passages"* tells
    them nothing. And the name of the place is the **document** of the
    source, not its label: the label is the citation mark (P1, P2), and
    *"Looking in P1"* is the mark and not the place.
115. **A cat that greets you differently every time is not greeting you.**
    Clicking her says the same line every time -- "Hello, I am PUPA. How
    can I help you?" -- and the line names who she is and what she is
    for.
116. **A cat that is left alone goes to sleep.** When the tab is hidden she
    curls up, and when you come back she stretches and says so. It costs
    nothing, and it is what a cat does.

## Things that are known to be awkward
""",
    ),
]


def patch(path: pathlib.Path, edits: list[tuple[str, str]], marker: str) -> bool:
    """Apply the edits to one file, keeping the endings it already had."""
    raw = path.read_bytes()
    crlf = raw.count(b"\r\n") > raw.count(b"\n") / 2
    text = raw.decode("utf-8").replace("\r\n", "\n")
    if marker in text:
        print(f"{path.name}: already patched")
        return False
    for old, new in edits:
        if old not in text:
            print(f"{path.name}: NOT FOUND -- {old.splitlines()[0][:70]}")
            return False
        text = text.replace(old, new, 1)
    out = text.replace("\n", "\r\n") if crlf else text
    path.write_bytes(out.encode("utf-8"))
    print(f"{path.name}: patched")
    return True


def main() -> int:
    ok = True
    ok &= patch(WEB / "app.js", JS_EDITS, "the name of the place is the document")
    ok &= patch(ROOT / "README.md", README_EDITS, "You can pet her")
    ok &= patch(ROOT / "AGENTS.md", AGENTS_EDITS, "A cat that is carried is carried")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
