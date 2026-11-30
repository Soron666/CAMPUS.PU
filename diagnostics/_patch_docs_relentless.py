"""A cat that is being carried wants to get out, and never stops saying so.

She was hanging still: a wriggle of a pixel and a half, a paw that
moved "a little", legs that swayed over two seconds.  That is a
**patient** cat being carried.  The student asked for relentless.

So the motion is a struggle and it is fast, and she says what she
wants in the bubble, again and again, and the nagging stops the moment
she is put down.

These are the checks that the struggle is there, that it is fast
enough to read as a struggle, and that the nagging cannot outlive the
carrying.
"""

from __future__ import annotations

import pathlib

ROOT = pathlib.Path(r"C:\Users\Rasel-HR\.minimax-agent\projects\campus-pu")

TEST_EDITS: list[tuple[str, str]] = [
    (
        '''class TestTheCarriedPoseIsDrawn(unittest.TestCase):''',
        '''class TestSheIsRelentlessWhenSheIsCarried(unittest.TestCase):
    """A cat that is being carried wants to get out, and never stops."""

    def setUp(self):
        self.css = _read("styles.css")
        self.js = _read("app.js")

    def test_the_body_wriggles(self):
        self.assertIn("pupa-carried-writhe", self.css)
        self.assertIn(".pupa.is-held .pupa-torso { animation: pupa-carried-writhe", self.css)

    def test_the_legs_kick_and_the_two_of_them_are_out_of_phase(self):
        """A cat's back legs do not kick in time with each other."""
        self.assertIn("pupa-carried-leg-kick", self.css)
        self.assertIn("pupa-carried-leg-kick-b", self.css)

    def test_the_head_turns_and_looks_back_over_her_shoulder(self):
        self.assertIn("pupa-carried-head", self.css)
        self.assertIn(".pupa.is-held .pupa-head { animation: pupa-carried-head", self.css)

    def test_the_arm_paws_and_the_paw_slides_off_her_eye(self):
        self.assertIn("pupa-carried-reach", self.css)
        self.assertIn("pupa-carried-paw", self.css)

    def test_the_tail_lashes_and_the_ears_go_flat(self):
        self.assertIn("pupa-carried-tail", self.css)
        self.assertIn("pupa-carried-ears", self.css)

    def test_the_struggle_is_fast(self):
        """A cat that wants out does not wriggle politely."""
        for name in (
            "pupa-carried-writhe",
            "pupa-carried-leg-kick",
            "pupa-carried-reach",
            "pupa-carried-paw",
            "pupa-carried-head",
        ):
            found = re.search(
                r"animation:\\s*" + re.escape(name) + r"\\s+([0-9.]+)s", self.css
            )
            self.assertIsNotNone(found, name + " has no duration")
            self.assertLess(
                float(found.group(1)),
                1.2,
                name + " is too slow to read as a struggle",
            )

    def test_she_keeps_saying_she_wants_down(self):
        self.assertIn("nagAboutBeingHeld", self.js)
        self.assertIn("Put me down.", self.js)
        self.assertIn("I want down.", self.js)
        self.assertIn("setInterval", self.js)

    def test_the_nagging_stops_when_she_is_put_down(self):
        self.assertIn("stopNag", self.js)
        found = re.search(r'name !== "held" && this\\.heldTimer', self.js)
        self.assertIsNotNone(found, "the nagging does not stop on its own")

    def test_the_nagging_starts_when_she_is_picked_up(self):
        found = re.search(r'setState\\("held"\\);\\s*self\\.nagAboutBeingHeld\\(\\)', self.js)
        self.assertIsNotNone(found, "being picked up does not start the nagging")


class TestTheCarriedPoseIsDrawn(unittest.TestCase):''',
    ),
]

README_EDITS: list[tuple[str, str]] = [
    (
        """* **She is carried the way a cat is carried.** Pick her up and she does
  not hang limply: one arm goes straight out to the side, the other paw
  comes up over her face, and her head is cocked over towards that paw.
""",
        """* **She wants to get out.** She is not patient about being carried. The
  body wriggles, the legs kick out of phase with each other, the arm
  paws at the air for the floor, the paw slides off her eye and
  scrabbles, the head turns away to look back over her shoulder, the
  ears go flat and the tail lashes -- and she **says so, over and
  over**, in the bubble: *"I am being carried. Say nothing."*, then
  *"Put me down."*, *"Put me down."*, *"I want down."* A cat that wants
  down says it once and then says it again.
* **She is carried the way a cat is carried.** Pick her up and she does
  not hang limply: one arm goes straight out to the side, the other paw
  comes up over her face, and her head is cocked over towards that paw.
""",
    ),
]

AGENTS_EDITS: list[tuple[str, str]] = [
    (
        """124. **The panel shows the reading the answer was built from.** A
    password session cannot renew itself over plain HTTP -- there is no
    way to answer Google's password prompt without a browser -- so a
    panel that makes a reading of its own says "sign in again" as soon
    as the session has gone old, while the answer, read in a browser,
    works. The record drawer shows the record the answering path keeps.
""",
        """124. **The panel shows the reading the answer was built from.** A
    password session cannot renew itself over plain HTTP -- there is no
    way to answer Google's password prompt without a browser -- so a
    panel that makes a reading of its own says "sign in again" as soon
    as the session has gone old, while the answer, read in a browser,
    works. The record drawer shows the record the answering path keeps.
125. **A carried cat wants out, and says so.** The motion of the
    carried pose is a struggle and not a sway: the body wriggles, the
    legs kick out of phase with each other, the arm paws at the air,
    the paw slides off her eye, the head turns to look back over her
    shoulder, the ears go flat and the tail lashes. **Each of those
    animations is under a second**, because a cat that wants out does
    not wriggle politely. She says so as well, and keeps saying it: the
    nagging is an interval, and `setState` stops it the moment the
    state is not "held", so it can never outlive the carrying.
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
    print(f"{path.name}: patched ({len(edits)} edits)")
    return True


def main() -> int:
    ok = True
    ok &= patch(
        ROOT / "tests" / "test_pupa_new.py",
        TEST_EDITS,
        "class TestSheIsRelentlessWhenSheIsCarried",
    )
    ok &= patch(ROOT / "README.md", README_EDITS, "**She wants to get out.**")
    ok &= patch(ROOT / "AGENTS.md", AGENTS_EDITS, "125. **A carried cat wants out")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
