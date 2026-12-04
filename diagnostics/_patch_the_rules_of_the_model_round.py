"""What this round taught, again: the model's words and the student's words.

Three rules came out of the last hour of work:

* the tips and the recommendation are written by the model, from the
  student's own record;
* the student's own words stay on the screen;
* a question that points at the answer before it is written out in full.

Usage:
    python diagnostics/_patch_the_rules_of_the_model_round.py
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
    if raw.count(old_bytes) > 1:
        raise SystemExit(f"the text to replace is not unique in {path.name} ({marker})")
    path.write_bytes(raw.replace(old_bytes, new_bytes, 1))
    print(f"  patched: {path.name} ({marker})")


RULES = '''184. **The tips and the recommendation are written by the model.** The
    offers beside the box used to be matched by rules: the line the
    student wrote was compared with the words of a command, and the
    closest one was offered.  That could not tell the difference
    between "what is due" -- which for this student means three
    assignments waiting in CSE437 -- and a generic "Assignments" chip.
    So the model is given the student's own record (their courses, the
    work that is waiting, their groups, what has just arrived) and the
    line they wrote, and it writes the questions they would usefully ask
    next.  It is also told the commands PUPA can run, because a model
    asked "what would this student ask next?" and told nothing about
    the assistant answered "Do I qualify for the Mid Exam Makeup
    Assignment?" to the line "what is my cgp".
185. **The rules answer whenever the model cannot.** A suggestion is a
    nicety, and a nicety that fails must not take the answer with it.
    The same is true of the model's answer when it cannot be read: the
    rules answer, and the student never sees an empty strip.
186. **The student's own words stay on the screen.** The tailoring is
    behind the answer and not in it: the recommendation says the line
    back to them, the bubble shows what they typed, and the
    conversation is stored with their words and not with the model's.
187. **A question that points at the answer before it is written out in
    full.** "When?" and "why?" cannot be answered by anybody on their
    own, and PUPA answered them with the refusal that says the question
    is outside what she is here for.  They are questions about the
    answer that came before them.  So the model is asked to write the
    full question -- "When does the next semester start?" -- and that is
    the question that is asked.  And when there is no model, the
    question before it is asked again, which is the old answer and the
    right one.
'''


def main() -> int:
    agents = ROOT / "AGENTS.md"

    splice(
        agents,
        '''    arrives in a group is a question that is being asked now, and not
    in a minute and a half.
## Things that are known to be awkward''',
        '''    arrives in a group is a question that is being asked now, and not
    in a minute and a half.
''' + RULES + '''## Things that are known to be awkward''',
        "the rules of the model round",
    )

    print("done")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
