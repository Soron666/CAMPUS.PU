"""Write down that the grabbing arm is gone.

The student looked at the carried pose and said: *remove the grabbing
arm from PUPA*.  An arm held out to the side, with a paw on the end of
it, reads as grabbing, and a cat that is being carried keeps her paws
close to her.

So the README and the rules say so too, and say **why**, so that the
arm is not put back by a later hand that is only trying to help.
"""

from __future__ import annotations

import pathlib

ROOT = pathlib.Path(r"C:\Users\Rasel-HR\.minimax-agent\projects\campus-pu")

README_EDITS: list[tuple[str, str]] = [
    (
        """* **She is carried the way a cat is carried.** Pick her up and she does
  not hang limply: one arm goes straight out to the side, the other paw
  comes up over her face, her head is cocked over towards the paw, and a
  hand is closed round her chest -- a palm, four fingers and a thumb. She
  is **not standing on anything**: the legs that reach the floor are put
  away and two legs that dangle are shown instead, bent at the knee with
  the feet turned back. A cat that is carried and still has her feet on
  the floor is a cat that is standing with a hand in the way. Put her
  down and she shakes herself off.
""",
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
    ),
]

AGENTS_EDITS: list[tuple[str, str]] = [
    (
        """122. **A carried pose is drawn, not transformed.** She does not stand on
    her feet while she is being carried: the legs that reach the floor
    are put away and legs that dangle are shown instead. A paw over the
    face has an outline of its own, or it is a patch of the same colour
    lying on her eye; and each finger of the hand has a dark edge under
    it, or the four of them run together into one striped blob.
""",
        """122. **A carried pose is drawn, not transformed.** She does not stand on
    her feet while she is being carried: the legs that reach the floor
    are put away and legs that dangle are shown instead. A paw over the
    face has an outline of its own, or it is a patch of the same colour
    lying on her eye; and each finger of the hand has a dark edge under
    it, or the four of them run together into one striped blob.
123. **No arm reaches out of the carried pose.** An arm held out to the
    side, with a paw on the end of it, reads as grabbing -- and a cat
    that is being held keeps her paws close to her. The student asked
    for that arm to be taken away, so it is not to be put back by a
    later hand that is only trying to help.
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
    ok &= patch(ROOT / "README.md", README_EDITS, "No arm reaches out")
    ok &= patch(ROOT / "AGENTS.md", AGENTS_EDITS, "123. **No arm reaches out")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
