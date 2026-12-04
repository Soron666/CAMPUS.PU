"""The rules of round two, written down.

The student asked "my marks 403" and was answered with a list of six
course codes and no mark.  The teacher's sheet was in the corpus the
whole time, with the student's own row and the mark of 25 in it.

So the rules this round are about a student's own shorthand, and about
the difference between what the record holds and what a file holds.

Usage:
    python diagnostics/_patch_the_rules_of_round_two.py
"""

from __future__ import annotations

import pathlib
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = pathlib.Path(__file__).resolve().parents[1]

RULES = '''168. **A number is a course.** "my marks 403" is "my CSE403 marks"
    with the letters left off, the way a student types on a phone. The
    **register** says which course the number is -- the course of the
    running semester, which is what the question means -- and the
    corpus writes that course on every row of the teacher's sheet, so
    the question is searched for with the code. The gate is asked about
    the question as the corpus writes it, "my marks CSE403", because
    "403" is not a word in a sheet that says "CSE403-17" on every row,
    and judging a student on a word the corpus never uses is how a
    question with the answer in it gets refused. The number is read
    only where the question is about a result: "room 403" is a room.
169. **One letter typed wrong is one course; one digit typed wrong is
    another.** "my CSC 403 result" is CSE403 with a letter gone wrong on
    a phone keyboard, and a student is not helped by being told their
    record holds no result for a course they are sitting in. The
    closeness is one **letter**, and only among the codes the record
    actually holds: CSE403 and CSE404 are two courses, and so are
    CSE403 and CSE401, which differ by a digit.
170. **The record says where the grade is missing, not that there is
    none.** "Your SIMS transcript holds no grade for CSE403" is true,
    and it can be answered from. "Your record holds no result" reads as
    "you have no mark", and that is false to a student whose teacher
    has sent them a sheet with the mark in it. The record knows what it
    holds; it does not speak for the files.
171. **The student's own row is found by their id.** The university
    gives a student an address that is their id
    ("241000001@student.presidency.edu.bd"), and the teacher's marks
    sheet prints that id beside every student's row. The register
    cannot say whose row a row of a sheet is -- a register holds
    courses, not students -- but the id can. A row that only carries
    the number in a long line of names and numbers is a table that was
    read badly, and it is not a row.
172. **A row that stops early is that row before it was filled in.** Two
    copies of the same sheet are often in the phone: the teacher posts
    it, and posts it again after a mark is written in. The row of the
    first copy is the **beginning** of the row of the second one, so
    the fuller row is the answer and the unfinished one is left out --
    quoting both would read as two marks. The row is looked for in
    every copy at once, not in one document at a time, or the copy that
    comes first in the ranking decides the answer.
173. **The library's own guard on the whole history is kept.** The
    bridge asks for the phone's history (`syncFullHistory: true`), and
    the library decides how much of it: the recent history carries this
    semester's files -- the marks sheets, the notices, the schedules --
    and the whole archive is another 1.6 GB of a phone's past that has
    nothing to do with the student's course work. The history arrives
    as its own event (`messaging-history.set`), not as messages, and
    the bridge has to listen for that event by name.


'''


def main() -> int:
    agents = ROOT / "AGENTS.md"
    raw = agents.read_bytes()
    eol = b"\r\n" if b"\r\n" in raw else b"\n"
    marker = b"## Things that are known to be awkward"
    if marker not in raw:
        raise SystemExit("the heading is not in AGENTS.md")
    if b"168. **A number is a course.**" in raw:
        print("  already done: the rules of round two are in AGENTS.md")
        return 0
    rules = RULES.replace("\n", eol.decode()).encode("utf-8")
    agents.write_bytes(raw.replace(marker, rules + marker, 1))
    print("  patched: AGENTS.md (the rules of round two)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
