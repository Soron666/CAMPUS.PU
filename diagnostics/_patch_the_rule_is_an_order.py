"""The rule is said as an instruction, not as a permission.

With the rule as it was worded, the model answered the Pathao question
six times out of eight and declined twice -- and a decline shows the
student the classroom passage quoted out.  A quarter of the time is not
good enough for the one thing the student asked for.

So the rule was measured against two other wordings, eight questions
each, on the passage the service really sends:

    W1  the rule as it was worded      answered 6, declined 2
    W2  the same rule, as an order     answered 8, declined 0
    W3  W2, and the topics named       answered 8, declined 0

The difference is one turn of the sentence: W1 *permitted* the model to
answer without a description, W2 and W3 *told* it to.  A model that is
allowed to decline, declines.  W3 goes in.

    C:\\Python314\\python.exe diagnostics\\_patch_the_rule_is_an_order.py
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
    prompts = ROOT / "campus_pu" / "llm" / "prompts.py"

    splice(
        prompts,
        '''    extra=(
        "9. Some of the sources are the student's coursework: their "
        "assignments, their materials, and what their teachers posted in "
        "the course. A question about what an assignment asks for, or "
        "what to include in it, is answered from those. The teacher's "
        "posts often say what the work is about -- a post that lists the "
        "topics of a course's exam tells the student what the work on that "
        "topic is. If the work itself carries no description, say that in "
        "one line and then give what the teacher's post says about it; do "
        "not decline the whole question because that one line is "
        "missing.\\n"
    ),
)
''',
        '''    extra=(
        "9. Some of the sources are the student's coursework: their "
        "assignments, their materials, and what their teachers posted in "
        "the course. A question about what an assignment asks for, or "
        "what to include in it, is answered from those. The teacher's "
        "posts say what the work is about: a post that lists the topics "
        "of a course's exam, or of an assignment, lists what the work on "
        "that topic is, and those topics ARE the answer to 'what do I "
        "need to include'. Give them. The assignment itself often carries "
        "no description in the classroom, and that is not a reason to "
        "refuse the question: say in one line that the classroom does not "
        "describe it, and then give what the teacher's post says about "
        "it. Answer this kind of question; do not decline it.\\n"
    ),
)
''',
        why="the rule is said as an order, and the topics are named",
    )

    print("done")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
