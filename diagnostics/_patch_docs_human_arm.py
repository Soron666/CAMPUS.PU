"""Put the record straight: PUPA's arm is hers, the hand was not.

The arm that was taken away was PUPA's own -- the one that goes
straight out to the side.  The arm that reads as grabbing is the
**human** one: the forearm coming in from the edge of the picture with
four fingers round her ribs.  That is a second creature, and it was
holding her like a claw.

So the hand is gone, PUPA's arm is back, and the rules say which is
which -- so that a later hand does not take away the wrong arm again.
"""

from __future__ import annotations

import pathlib

ROOT = pathlib.Path(r"C:\Users\Rasel-HR\.minimax-agent\projects\campus-pu")

TEST_EDITS: list[tuple[str, str]] = [
    (
        '''    def test_there_is_no_arm_reaching_out(self):
        """The arm that went out to the side has been taken away.

        An arm held out like that, with a paw on the end of it, reads
        as grabbing.  A cat that is being carried keeps her paws close
        to her, and the student asked for the arm to be removed.
        """
        self.assertNotIn("pupa-carried-arm-out", self.html)
        self.assertNotIn("pupa-carried-paw-out", self.html)
        self.assertNotIn("pupa-carried-arm-out", self.css)
        self.assertNotIn("pupa-carried-reach", self.css)
''',
        '''    def test_the_arm_that_goes_out_to_the_side_is_drawn(self):
        """One arm straight out to the side, the way the picture shows it.

        This arm is PUPA's own.  It was taken away once by mistake --
        the arm that reads as grabbing is the human one.
        """
        self.assertIn("pupa-carried-arm-out", self.html)
        self.assertIn("pupa-carried-paw-out", self.html)
        self.assertIn("pupa-carried-reach", self.css)

    def test_there_is_no_human_arm_round_her(self):
        """The hand that was carrying her read as a second creature.

        It was drawn as a forearm coming in from the edge of the
        picture with four fingers round her ribs, and it looked like
        something else was grabbing her.  The somebody who is carrying
        her is not part of the cat.
        """
        self.assertNotIn("pupa-carried-hand", self.html)
        self.assertNotIn("cat-hand", self.html)
        self.assertNotIn("cat-hand", self.css)
        self.assertNotIn("pupa-carried-grip", self.css)
''',
    ),
    (
        '''    def test_the_hand_that_is_carrying_her_is_drawn(self):
        self.assertIn("pupa-carried-hand", self.html)
        self.assertIn("cat-hand-palm", self.html)
        self.assertIn("--cat-hand", self.css)

''',
        "",
    ),
    (
        '''    def test_the_pose_is_shown_only_while_she_is_carried(self):
        self.assertIn(".pupa.is-held .pupa-carried-paw-up", self.css)
        self.assertIn(".pupa.is-held .pupa-carried-hand", self.css)
        # The parts are put away the rest of the time.  The rule is
        # looked for with a pattern, because the file's own line
        # endings are not the ones in this file.
        hidden = re.search(
            r"\\.pupa-carried-paw-up,\\s*"
            r"\\.pupa-carried-hand \\{ display: none; \\}",
            self.css,
        )
        self.assertIsNotNone(hidden, "the carried pose is never put away")
''',
        '''    def test_the_pose_is_shown_only_while_she_is_carried(self):
        self.assertIn(".pupa.is-held .pupa-carried-arm-out", self.css)
        self.assertIn(".pupa.is-held .pupa-carried-paw-up", self.css)
        # The parts are put away the rest of the time.  The rule is
        # looked for with a pattern, because the file's own line
        # endings are not the ones in this file.
        hidden = re.search(
            r"\\.pupa-carried-arm-out,\\s*"
            r"\\.pupa-carried-paw-up \\{ display: none; \\}",
            self.css,
        )
        self.assertIsNotNone(hidden, "the carried pose is never put away")
''',
    ),
    (
        '''    def test_the_hand_has_four_fingers_and_a_thumb(self):
        self.assertEqual(self.html.count("cat-hand-finger\\""), 4)
        self.assertIn("cat-hand-thumb", self.html)
        # Each finger has a dark edge under it, or the four of them run
        # together into one striped blob.
        self.assertEqual(self.html.count("cat-hand-finger-edge\\""), 4)
        self.assertIn(".cat-hand-finger-edge", self.css)

''',
        "",
    ),
]

README_EDITS: list[tuple[str, str]] = [
    (
        """* **She is carried the way a cat is carried.** Pick her up and she does
  not hang limply: a paw comes up over her face, her head is cocked over
  towards the paw, and a hand is closed round her chest -- a palm, four
  fingers and a thumb. She is **not standing on anything**: the legs that
  reach the floor are put away and two legs that dangle are shown
  instead, bent at the knee with the feet turned back. A cat that is
  carried and still has her feet on the floor is a cat that is standing
  with a hand in the way. **No arm reaches out** -- an arm held out to
  the side, with a paw on the end of it, reads as grabbing, and a cat
  that is being held keeps her paws close to her. Put her down and she
  shakes herself off.
""",
        """* **She is carried the way a cat is carried.** Pick her up and she does
  not hang limply: one arm goes straight out to the side, the other paw
  comes up over her face, and her head is cocked over towards that paw.
  She is **not standing on anything**: the legs that reach the floor are
  put away and two legs that dangle are shown instead, bent at the knee
  with the feet turned back. A cat that is carried and still has her
  feet on the floor is a cat that is standing with a hand in the way.
  **The somebody who is carrying her is not part of the cat** -- the hand
  that was drawn round her chest read as a second creature grabbing her,
  and it is gone. Put her down and she shakes herself off.
""",
    ),
]

AGENTS_EDITS: list[tuple[str, str]] = [
    (
        """123. **No arm reaches out of the carried pose.** An arm held out to the
    side, with a paw on the end of it, reads as grabbing -- and a cat
    that is being held keeps her paws close to her. The student asked
    for that arm to be taken away, so it is not to be put back by a
    later hand that is only trying to help.
""",
        """123. **The carried pose is the cat, and only the cat.** One arm out to
    the side, the other paw up over her face, her head cocked over
    towards it, and the legs that dangle. The human hand that was drawn
    round her chest read as a second creature grabbing her, and it is
    gone: **the somebody who is carrying her is not part of the cat.**
    The first attempt at this rule took away the wrong arm -- PUPA's
    own. The arm that reads as grabbing is the human one.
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
        "The first attempt at this rule took away the wrong arm",
    )
    ok &= patch(ROOT / "README.md", README_EDITS, "The somebody who is carrying her is not part of the cat")
    ok &= patch(ROOT / "AGENTS.md", AGENTS_EDITS, "The first attempt at this rule took away the wrong arm")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
