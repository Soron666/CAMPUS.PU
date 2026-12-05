"""A read that brought back records is not a failed read.

The state said "the last read failed" while ninety-three records had
come back and only one page -- the attendance page, which is the slow
one -- had timed out.  The state is about the read, and the error is
said beside it.

    C:\\Python314\\python.exe diagnostics\\_patch_the_state_is_about_the_read.py
"""

from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def splice(path: pathlib.Path, old: str, new: str, *, why: str) -> None:
    """Replace ``old`` with ``new``, in the file's own line endings."""

    data = path.read_bytes()
    text = data.decode("utf-8")
    eol = "\r\n" if "\r\n" in text else "\n"
    old_block = old.replace("\n", eol)
    new_block = new.replace("\n", eol)
    if old_block not in text:
        if new_block in text:
            print(f"  already done: {why}")
            return
        raise SystemExit(f"  NOT FOUND in {path.name}: {why}")
    if text.count(old_block) != 1:
        raise SystemExit(f"  ambiguous in {path.name}: {why}")
    path.write_bytes(text.replace(old_block, new_block).encode("utf-8"))
    print(f"  patched: {why}")


def main() -> int:
    api = ROOT / "campus_pu" / "api" / "accounts.py"

    splice(
        api,
        '''        "state": (
            "not read yet"
            if not fetched
            else ("read, " + str(facts) + " records")
            if not error
            else "the last read failed"
        ),
''',
        '''        # The state is about the **read**: a read that brought back
        # records is not a failed read, even when one page of it failed
        # and the error says which one.  Ninety-three records and one
        # page that timed out is a read with a problem in it, not a
        # failure.
        "state": (
            "not read yet"
            if not fetched
            else ("read, " + str(facts) + " records")
            if facts
            else "the last read failed"
        ),
''',
        why="the state is about the read",
    )

    print("done")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
