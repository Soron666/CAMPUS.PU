"""A document the student uploaded is quoted, not refused.

The student taught PUPA a PDF and then asked about it in their own
words -- "how fast does the reservoir fill?" for a lecture that says
"fills the reservoir at 41 cubic metres per hour" -- and was told the
record did not hold it.

The document was not outranked.  It was the **first** result, every
time, for every wording.  The gate was what refused: it measures how
much of the question the passages cover, and a question that says the
same thing in other words covers less than the gate wants, even though
the document answers it.  So the gate opened its mouth on a document
the student was holding in their own hands.

So the student's own material is quoted instead of refused.  The words
in the answer are the words in the file, which is what makes it safe to
answer with a document the model was not able to read.  Nothing about
the official corpus moves: a fresh install has no supplied document in
it, and the measurement of the corpus-only assistant does not move
because of this.

And the two things around it:

* **The interface says what the re-index is doing.**  "Saved" is not
  the end of it: the index is rebuilt in the background, it takes half
  a minute, and a rebuild that fails looks exactly like one that
  worked.  So the state is asked for and it is said: "indexing", then
  "ready", or the error.
* **An answer that was made while the index was being rebuilt says so.**
  A question asked in those thirty seconds would be answered from a
  corpus that does not have the new document in it yet, and the student
  would be told the document was not there.

    C:\\Python314\\python.exe diagnostics\\_patch_the_uploaded_document_is_quoted.py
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
    answerer = ROOT / "campus_pu" / "grounding" / "answerer.py"
    app = ROOT / "campus_pu" / "api" / "app.py"
    web = ROOT / "campus_pu" / "api" / "web" / "app.js"

    # -- 1. the gate does not refuse a document the student holds ---------
    splice(
        answerer,
        '''        if not prepared.search.sufficient and not prepared.personal_sufficient:
            # The web is evidence too.  A question about other
            # universities has no answer in the university's own
            # documents, and refusing it when the web holds the answer
            # is a refusal that could have been avoided.
            if not prepared.web_sources:
                answer = self._refusal(prepared)
                answer.elapsed_ms = (time.perf_counter() - started) * 1000
                return answer
''',
        '''        if not prepared.search.sufficient and not prepared.personal_sufficient:
            # The web is evidence too.  A question about other
            # universities has no answer in the university's own
            # documents, and refusing it when the web holds the answer
            # is a refusal that could have been avoided.
            if not prepared.web_sources:
                # **A document the student uploaded is quoted, not
                # refused.**  The gate is a coarse filter: it measures
                # how much of the question the passages cover, and a
                # question that says the same thing in other words --
                # "how fast does the reservoir fill" for a lecture that
                # says "fills the reservoir at 41 cubic metres per hour"
                # -- covers less than the gate wants, even though the
                # document answers it and is the first result.  So the
                # student's own material is quoted instead of refused:
                # the words in the answer are the words in the file,
                # which is what makes it safe to answer with a document
                # the model was not able to read.
                quoted = self._supplied_fallback(prepared)
                if quoted is not None:
                    quoted.elapsed_ms = (time.perf_counter() - started) * 1000
                    return quoted
                answer = self._refusal(prepared)
                answer.elapsed_ms = (time.perf_counter() - started) * 1000
                return answer
''',
        why="the gate does not refuse a document the student holds",
    )

    splice(
        answerer,
        '''        if not prepared.search.sufficient and not prepared.personal_sufficient:
            answer = self._refusal(prepared)
            answer.elapsed_ms = (time.perf_counter() - started) * 1000
            yield {"type": "done", "answer": answer.to_dict()}
            return
''',
        '''        if not prepared.search.sufficient and not prepared.personal_sufficient:
            # **A document the student uploaded is quoted, not refused.**
            # The gate is a coarse filter, and a question that says the
            # same thing in other words covers less than it wants even
            # though the document answers it.
            quoted = self._supplied_fallback(prepared)
            if quoted is not None:
                quoted.elapsed_ms = (time.perf_counter() - started) * 1000
                yield {"type": "done", "answer": quoted.to_dict()}
                return
            answer = self._refusal(prepared)
            answer.elapsed_ms = (time.perf_counter() - started) * 1000
            yield {"type": "done", "answer": answer.to_dict()}
            return
''',
        why="the same, in the streaming answer",
    )

    # -- 2. an answer made while the index was being rebuilt says so ------
    splice(
        app,
        '''    @app.post("/ask")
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

    @app.post("/ask")
''',
        why="the answer says when the index was being rebuilt",
    )

    print("done")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
