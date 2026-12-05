"""The two decisions of the SIMS round, written where the decisions live.

    C:\\Python314\\python.exe diagnostics\\_patch_the_rules_of_the_sims.py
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
    agents = ROOT / "AGENTS.md"

    splice(
        agents,
        """    older one.
## Things that are known to be awkward
""",
        """    older one.
194. **A connection that says nothing is not a connection.** The SIMS card
    showed a green badge and the words "password saved".  The badge said
    the credentials were saved, and nothing else: not when the record
    was last read, not how much came back, and not why it failed when
    it failed.  A student with a working SIMS account and an empty
    record could not tell those two apart.  So the record is read when
    the connector is connected, and what came back is kept beside it --
    when it was read, how many records, and what went wrong.  And the
    card says it, with a button that reads the record now: "241000001 ·
    last read 6 Dec, 00:23 · 93 records · last error: attendance: SIMS
    did not answer in time" is an answer, and a green badge is not.
195. **The sign-in is the form's own sign-in, and the reason for a
    failure is said.** CakePHP carries a token in the hidden fields of
    its forms and checks it when the form is posted; a post without
    them is not the post the form makes, and the sign-in then fails
    quietly -- the page comes back, it is neither the login form nor
    the student area, and there is nothing to say why.  So the form is
    read first and its own fields are sent back with it.  And a failed
    read says what failed: the reason travels **with the reading** and
    not in the notes, because the notes are shared and a reason that
    sits in them belongs to whoever collects them next.  "SIMS signed
    in, but no record could be read from it", said about a sign-in that
    never happened, is a false thing to tell a student.
## Things that are known to be awkward
""",
        why="the rules of the SIMS round",
    )

    print("done")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
