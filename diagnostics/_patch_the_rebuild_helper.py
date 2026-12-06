"""The helper that says the index was being rebuilt.

The first patch of this pair put the note in the two places that
answer a question, and the helper it calls was never written: the
anchor it looked for was a route decorator that is not spelled that
way here.  So the helper is written now, next to the plain surface
that uses it.

    C:\\Python314\\python.exe diagnostics\\_patch_the_rebuild_helper.py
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
    app = ROOT / "campus_pu" / "api" / "app.py"

    splice(
        app,
        '''    def ask(payload: AskRequest, request: Request) -> AskResponse:
        assistant = _assistant()
''',
        '''    def _the_index_is_being_rebuilt() -> str:
        """What the student is told when the index is mid-rebuild.

        The index is rebuilt in the background after a document is
        taught, and it takes half a minute.  A question asked in those
        seconds is answered from a corpus that does not have the new
        document in it yet, and the student would be told the document
        was not there -- which is true of the index and false of their
        file.
        """

        try:
            from ..knowledge import reindex_status

            state = reindex_status()
        except Exception:  # noqa: BLE001 - the state is a courtesy, not a gate
            return ""
        if not state.get("running"):
            return ""
        return (
            "The index was being rebuilt while this was answered, so a "
            "document you taught a moment ago may not be in the answer yet."
        )

    def ask(payload: AskRequest, request: Request) -> AskResponse:
        assistant = _assistant()
''',
        why="the helper that says the index was being rebuilt",
    )

    print("done")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
