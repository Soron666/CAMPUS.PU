"""The rule of the cards, and of the refresh.

Two rules came out of this round:

* the cards are ordered by **what the student needs now** -- the clock --
  and not only by the words;
* the cards are asked for again **from time to time**, so that what the
  student needs this week is not what they needed last week.

Usage:
    python diagnostics/_patch_the_rule_of_the_cards.py
"""

from __future__ import annotations

import pathlib
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = pathlib.Path(__file__).resolve().parents[1]


def splice(path: pathlib.Path, old: str, new: str, marker: str) -> None:
    """Put ``new`` in place of ``old``, keeping the file's own line endings."""

    raw = path.read_bytes()
    eol = b"\r\n" if b"\r\n" in raw else b"\n"
    old_bytes = old.replace("\n", eol.decode()).encode("utf-8")
    new_bytes = new.replace("\n", eol.decode()).encode("utf-8")
    if old_bytes not in raw:
        if new_bytes in raw:
            print(f"  already done: {path.name} ({marker})")
            return
        raise SystemExit(f"the text to replace is not in {path.name} ({marker})")
    if raw.count(old_bytes) > 1:
        raise SystemExit(f"the text to replace is not unique in {path.name} ({marker})")
    path.write_bytes(raw.replace(old_bytes, new_bytes, 1))
    print(f"  patched: {path.name} ({marker})")


RULES = '''189. **The cards are ordered by what the student needs now.** The
    score says whether a thing matters **at all** -- the words in it --
    and the need says whether it matters **today**.  Ordered by the
    score alone, a message from last month about marks sat at the top
    of the list, above the assignment that was due tomorrow, because it
    said the word "exam" and nothing else did.  So there is a second
    number, and the two ladders are interleaved on purpose: an action
    needed today outranks information, and information from today
    outranks work that is due next week.  Work that is past its due
    date is the most needed thing there is, and work that has already
    been handed in is not needed at all.
190. **The cards are asked for again from time to time.** What matters
    now is not the same thing at nine in the morning as it is at nine at
    night, and a message that arrives while the drawer is open is a
    thing the student needs to see.  So the panel is asked again every
    two minutes while it is open, and again the moment the student
    comes back to the tab; and the row under the box -- the questions
    the model wrote from the student's own record -- is asked again
    every two minutes too.
'''


def main() -> int:
    agents = ROOT / "AGENTS.md"

    splice(
        agents,
        '''    commands are already in that row and saying "Classrooms" twice says
    nothing twice.
## Things that are known to be awkward''',
        '''    commands are already in that row and saying "Classrooms" twice says
    nothing twice.
''' + RULES + '''## Things that are known to be awkward''',
        "the rules of the cards",
    )

    print("done")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
