"""The three decisions this round, written where the decisions live.

    C:\\Python314\\python.exe diagnostics\\_patch_the_rules_of_the_work.py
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
        """    every two minutes too.
## Things that are known to be awkward
""",
        """    every two minutes too.
191. **A question about the student's own work is answered out of that
    work.** "What do I need to include in the Assignment on Pathao's Web
    Technologies for 263 CSE403.17 Internet and Web Technologies?" was
    answered with the courses, the timetable, the profile, the register
    and the classroom quoted one after another, and no answer.  Three
    faults, one question.  The course code in the question made the
    register be read as well -- but the register is not what answers a
    question about the work in a course, and the model was handed six
    passages and answered none of them.  So a question about the
    coursework reads the coursework and nothing else.  And "Internet
    **and** Web Technologies" is a course title, not two questions: the
    two halves of a question have to be about different things before it
    counts as two.
192. **The coursework is not the record.** The record holds the
    student's facts: their CGPA, their dues, the courses on their
    register.  The coursework holds what the teacher **wrote**, and what
    the work itself asks for.  A model told to answer from the record
    read the coursework as more of the same and declined -- "I could not
    find that in the Presidency University documents I have" -- while
    the teacher's own post, in front of it, listed the very topics the
    assignment was about.  So the model is told what those sources are
    for, and the rule is said as an order, not as a permission: a model
    that is allowed to decline, declines.  Measured on the same
    question, on the passage the service really sends: worded as a
    permission, six answers out of eight; worded as an order, eight out
    of eight.
193. **A reading that holds less is not a newer truth.** The classroom
    is read live, and the reading is not always whole: the cards
    sometimes come back empty, and the coursework and the stream
    sometimes come back with half of what they held last time.  Such a
    reading was written over the copy that held everything, so the copy
    held nothing, and the answer was built on a classroom with one post
    and no words in it.  So a reading is weighed -- the courses, the
    assignments, the posts, the words in them -- and a reading that
    weighs less than the copy already kept is not kept.  The kept copy
    is used instead, and the student is told that they are reading an
    older one.
## Things that are known to be awkward
""",
        why="the rules of the work",
    )

    print("done")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
