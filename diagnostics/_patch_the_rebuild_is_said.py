"""An answer made while the index was being rebuilt says so.

The index is rebuilt in the background after a document is taught, and
it takes half a minute.  A question asked in those seconds is answered
from a corpus that does not have the new document in it yet -- and the
student would be told the document was not there, which is true of the
index and false of their file.

So both surfaces say it: the plain one, and the one the browser reads.

    C:\\Python314\\python.exe diagnostics\\_patch_the_rebuild_is_said.py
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
        '''        answer = assistant.ask(payload.question, top_k=payload.top_k, personal=personal)
        body = answer.to_dict()
        citations = body.pop("citations", None)
        body.pop("retrieval", None)
''',
        '''        answer = assistant.ask(payload.question, top_k=payload.top_k, personal=personal)
        body = answer.to_dict()
        citations = body.pop("citations", None)
        body.pop("retrieval", None)
        rebuilding = _the_index_is_being_rebuilt()
        if rebuilding:
            body["warnings"] = list(body.get("warnings") or []) + [rebuilding]
''',
        why="the plain surface says the index was being rebuilt",
    )

    splice(
        app,
        '''                    answer.pop("retrieval", None)
                    answer.pop("retrieved_documents", None)
                    conversation.add(
''',
        '''                    answer.pop("retrieval", None)
                    answer.pop("retrieved_documents", None)
                    rebuilding = _the_index_is_being_rebuilt()
                    if rebuilding:
                        answer["warnings"] = list(answer.get("warnings") or []) + [
                            rebuilding
                        ]
                    conversation.add(
''',
        why="the browser's surface says the index was being rebuilt",
    )

    print("done")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
