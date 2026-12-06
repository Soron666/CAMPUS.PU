"""The /ask route is the /ask route again.

The helper was written between the decorator and the function it
decorated, so the route pointed at the helper: "/ask" answered with a
sentence about the index and the service answered 500 for every
question.

The helper goes above the decorator, and the decorator goes back on
the function.

    C:\\Python314\\python.exe diagnostics\\_patch_the_ask_route_is_the_ask_route.py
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
        '''    @app.post("/ask", response_model=AskResponse)
    def _the_index_is_being_rebuilt() -> str:
''',
        '''    def _the_index_is_being_rebuilt() -> str:
''',
        why="the helper is not the route any more",
    )

    splice(
        app,
        '''            "document you taught a moment ago may not be in the answer yet."
        )

    def ask(payload: AskRequest, request: Request) -> AskResponse:
''',
        '''            "document you taught a moment ago may not be in the answer yet."
        )

    @app.post("/ask", response_model=AskResponse)
    def ask(payload: AskRequest, request: Request) -> AskResponse:
''',
        why="the route is back on the plain surface",
    )

    print("done")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
