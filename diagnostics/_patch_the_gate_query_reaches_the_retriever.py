"""The gate query has to reach the retriever.

The extra keywords are put into ``search_kwargs`` before the course code
is known, so the gate query that the course code gives -- the question
with the number written as the course -- was left on the floor.

Usage:
    python diagnostics/_patch_the_gate_query_reaches_the_retriever.py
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
    path.write_bytes(raw.replace(old_bytes, new_bytes, 1))
    print(f"  patched: {path.name} ({marker})")


def main() -> int:
    answerer = ROOT / "campus_pu" / "grounding" / "answerer.py"

    splice(
        answerer,
        """            gate_query = personal_layer.with_the_course_named(
                gate_query if gate_query is not None else question, named_course
            )

        search = self.retriever.search(search_query, top_k=top_k, **search_kwargs)""",
        """            gate_query = personal_layer.with_the_course_named(
                gate_query if gate_query is not None else question, named_course
            )
            # The extra keywords were put together before the course was
            # known, so the gate query is handed over here as well.
            search_kwargs["gate_query"] = gate_query

        search = self.retriever.search(search_query, top_k=top_k, **search_kwargs)""",
        "the gate query reaches the retriever",
    )

    print("done")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
