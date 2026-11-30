"""The circular import between the corpus and the knowledge store.

``campus_pu.knowledge`` imports the corpus's models, and the corpus's
pipeline imports ``MANUAL_DIRNAME`` back from the knowledge store.
Whichever is imported **first** works; the other one fails with
``cannot import name 'MANUAL_DIRNAME' from partially initialized
module``.

That is a real defect and not only a tidiness one: a script that
imports the knowledge store before anything else -- and the tests do
exactly that -- cannot start at all.

The fix is to make the pipeline's use of the name a **late** import, so
the knowledge store is fully loaded by the time the pipeline asks for
the name.  The name still has one home; it is simply fetched when it
is needed rather than at the top of the file.
"""

from __future__ import annotations

import pathlib

PKG = pathlib.Path(__file__).resolve().parent.parent / "campus_pu"


def patch(name: str, old: str, new: str, marker: str) -> bool:
    path = PKG / name
    text = path.read_bytes().decode("utf-8")
    crlf = "\r\n" in text
    work = text.replace("\r\n", "\n")
    if marker in work:
        print("  already done:", name, marker)
        return False
    if work.count(old) != 1:
        print("  FAILED:", name, "the anchor was found", work.count(old), "times")
        return False
    work = work.replace(old, new)
    if crlf:
        work = work.replace("\n", "\r\n")
    path.write_bytes(work.encode("utf-8"))
    print("  patched:", name, marker)
    return True


IMPORTS_OLD = """from ..config import Settings
from ..knowledge import MANUAL_DIRNAME
from ..retrieval.dense import CachedEmbeddingBackend, EmbeddingBackend, build_backend
"""

IMPORTS_NEW = """from ..config import Settings
from ..retrieval.dense import CachedEmbeddingBackend, EmbeddingBackend, build_backend
"""

USE_OLD = """    boilerplate_stats = {"removed": 0, "kept": 0, "distinct_blocks": 0}
    text_like = {"txt", "md", "html"}
"""

USE_NEW = """    # The name of the folder that holds what the student supplied.  It
    # is fetched here and not at the top of the file, because the
    # knowledge store imports this module's package and importing it
    # back at the top makes one of the two impossible to import first.
    from ..knowledge import MANUAL_DIRNAME

    boilerplate_stats = {"removed": 0, "kept": 0, "distinct_blocks": 0}
    text_like = {"txt", "md", "html"}
"""


def main() -> int:
    made = 0
    made += patch("corpus/pipeline.py", IMPORTS_OLD, IMPORTS_NEW, "cycle-1")
    made += patch("corpus/pipeline.py", USE_OLD, USE_NEW, "cycle-2")
    print("patches made:", made)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
