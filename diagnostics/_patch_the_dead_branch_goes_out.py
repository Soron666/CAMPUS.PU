"""The dead branch is taken out.

The branch that quoted the student's own document when the gate
refused could never run: the passages the gate rejected are cleared
before the answer is built ("passages the answerer rejected are not
about the question, and putting them in front of the model would only
invite it to quote them"), so there was nothing left for it to look
at.

Shipping code that cannot run is worse than shipping nothing, so it
goes out.  What is left of this round is the two things that were
measured to be broken: the interface did not say what the re-index was
doing, and an answer made while the index was being rebuilt did not
say so either.

    C:\\Python314\\python.exe diagnostics\\_patch_the_dead_branch_goes_out.py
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

    splice(
        answerer,
        '''            if not prepared.web_sources:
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
''',
        '''            if not prepared.web_sources:
                answer = self._refusal(prepared)
''',
        why="the branch that could never run goes out",
    )

    splice(
        answerer,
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
''',
        '''        if not prepared.search.sufficient and not prepared.personal_sufficient:
            answer = self._refusal(prepared)
''',
        why="and the same, in the streaming answer",
    )

    print("done")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
