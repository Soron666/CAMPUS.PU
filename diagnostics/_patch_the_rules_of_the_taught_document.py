"""The rules of the taught-document round, written where the decisions live.

    C:\\Python314\\python.exe diagnostics\\_patch_the_rules_of_the_taught_document.py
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
        """    never happened, is a false thing to tell a student.
## Things that are known to be awkward
""",
        """    never happened, is a false thing to tell a student.
196. **The state of the re-index is said.** "Saved" is not the end of
    it: the index is rebuilt in the background, it takes about half a
    minute, and a rebuild that fails looks exactly like one that
    worked -- the error goes into the state and nothing else happens, so
    a student whose file did not reach the index was told it had.  So
    the state is asked for and it is said: "indexing", then "ready" --
    or the error, which is the one thing that must not be swallowed.
    And an answer that was made while the index was being rebuilt says
    so, because a question asked in those seconds is answered from a
    corpus that does not have the new document in it yet, and the
    student would be told the document was not there -- which is true
    of the index and false of their file.
197. **A document the student taught was never outranked.** It was said
    that the official pages can outrank an uploaded PDF, and the
    measurement said otherwise: the document was the **first** result,
    every time, for every wording.  What refused the question was the
    gate's coverage rule, which measures the question in **words** -- and
    a paraphrase shares no words with the document: "how fast" is not
    "41 cubic metres per hour", and "what should I write about it" is an
    instruction no document can hold.  Loosening that rule for the
    student's own material loosens it for the whole corpus, so it is a
    decision about the gate, and it is not made quietly.
## Things that are known to be awkward
""",
        why="the rules of the taught-document round",
    )

    print("done")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
