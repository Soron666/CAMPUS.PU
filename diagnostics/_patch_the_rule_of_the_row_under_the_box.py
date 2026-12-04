"""The row under the box holds the questions that are about this student.

The model writes the chips from the student's own record, and they were
being put on the welcome screen -- the one screen a student sees once.
The row under the box is where the student is looking.

And a chip that repeats a command is worth nothing: the commands are
already in that row, so saying "Classrooms" twice says nothing twice.

Usage:
    python diagnostics/_patch_the_rule_of_the_row_under_the_box.py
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


def main() -> int:
    agents = ROOT / "AGENTS.md"

    splice(
        agents,
        '''    question before it is asked again, which is the old answer and the
    right one.
## Things that are known to be awkward''',
        '''    question before it is asked again, which is the old answer and the
    right one.
188. **The questions the model wrote go in the row under the box.** They
    were being put on the welcome screen -- the one screen a student
    sees once -- and the row under the box is where the student is
    looking.  A chip that repeats a command is left out, because the
    commands are already in that row and saying "Classrooms" twice says
    nothing twice.
## Things that are known to be awkward''',
        "the rule of the row under the box",
    )

    print("done")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
