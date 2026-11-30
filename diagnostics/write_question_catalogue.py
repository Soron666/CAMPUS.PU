"""Write the catalogue of questions as a plain text file for students.

The catalogue in ``benchmark/student_questions.json`` is the measured
inventory of the question space.  This writes it out as something a
student can read: grouped by where the answer has to come from, with
the questions written the way students write them, and with the ones
that have no answer marked as such -- because a refusal there is the
right answer, and a student deserves to know which is which before
asking.

    python diagnostics/write_question_catalogue.py
"""

from __future__ import annotations

import json
from pathlib import Path

CATALOGUE = Path("benchmark/student_questions.json")
OUT = Path("QUESTIONS-A-STUDENT-CAN-ASK.txt")

GROUPS = [
    (
        "record",
        "YOUR OWN RECORD (SIMS)",
        "The answer is in your own student record.  Sign in and it is "
        "yours alone.",
    ),
    (
        "document",
        "THE FILES YOU HAVE UPLOADED",
        "The answer is in a file you have given the assistant -- your exam "
        "routine, your notice, your own notes.",
    ),
    (
        "corpus",
        "THE UNIVERSITY'S PUBLISHED DOCUMENTS",
        "The answer is in what the university has published: the "
        "admissions pages, the fees, the curriculum, the notices.",
    ),
    (
        "calculation",
        "ARITHMETIC OVER WHAT YOU ALREADY HAVE",
        "The answer is a sum, a count or a comparison over the record or "
        "the documents -- done in code, so the figures are exact.",
    ),
    (
        "web",
        "OUTSIDE THE UNIVERSITY",
        "The answer is not in the university at all, and the web is the "
        "only place it can come from.  Such an answer is marked as "
        "external.",
    ),
]

HEADER = """CAMPUS.PU -- THE QUESTIONS A STUDENT CAN ASK
Presidency University, Department of Computer Science & Engineering
=============================================================

This is the inventory of what you can ask CAMPUS.PU: every kind of
question a student of this university asks, written the way students
write it, including the ways they get it wrong.

{count} questions are listed below.  {answerable} of them have an answer
in your account (your SIMS record), in the files you have uploaded, in
the university's published documents, or in arithmetic over those.

The other {refusals} have no answer anywhere -- not in your record, not
in a file, not on the university website -- and for those the assistant
says so plainly and says why.  A refusal there is the correct answer,
not a failure, and they are listed at the end of this file.

Ask in whatever shape your question arrives in:

  * the way you talk        "whats the date of my final exam"
  * a fragment              "theory final"      "cse322 exam date"
  * with a typo             "plz tell me the fees for msc"
  * in Bangla               "আমার ফাইনাল পরীক্ষার তারিখ কবে?"
  * in two languages        "What is the semester fee of BSc in CSE?"
  * by voice                the microphone button in the chat
  * as a follow-up          "and the room?"
  * two questions at once   "What is my CGPA and my attendance?"

A question about your own record is answered from your record.  A
question about the university is answered from the university's own
documents.  A question about the world is answered from the web, and
marked as external so you can tell.

"""

FOOTER = """
HOW TO READ THIS FILE
---------------------
Each question is listed with its number and, under it, the reason it
is here -- what the answer comes from, or why there is no answer.

  [answered]      there is an answer, and the assistant gives it
  [no answer]     there is none, and the assistant says so and says why

A refusal on a [no answer] question is a pass.  A refusal on an
[answered] question is a gap, and it is counted as one.
"""


def wrap(text: str, width: int = 78, indent: str = "        ") -> list[str]:
    """The notes, wrapped under the question."""

    words = (text or "").split()
    if not words:
        return []
    lines: list[str] = []
    current = indent
    for word in words:
        if len(current) + len(word) + 1 > width and current.strip():
            lines.append(current.rstrip())
            current = indent
        current += word + " "
    if current.strip():
        lines.append(current.rstrip())
    return lines


def main() -> int:
    data = json.loads(CATALOGUE.read_text(encoding="utf-8"))
    questions = data["questions"]
    answerable = sum(1 for entry in questions if entry.get("answerable"))
    refusals = len(questions) - answerable

    lines = [
        HEADER.format(
            count=len(questions), answerable=answerable, refusals=refusals
        ).rstrip()
    ]

    for source, title, blurb in GROUPS:
        entries = [
            entry
            for entry in questions
            if entry.get("source") == source and entry.get("answerable")
        ]
        if not entries:
            continue
        lines.append("")
        lines.append(title)
        lines.append("-" * len(title))
        lines.append(blurb)
        lines.append("")
        for entry in entries:
            lines.append(f"  [{entry['id']}]  {entry['question']}")
            note = entry.get("notes") or ""
            if note:
                lines.extend(wrap(note))
            lines.append("")

    # Every question with no answer anywhere, in one place.  They are
    # not scattered through the groups above: a question that has no
    # answer is not a question about the record or about the corpus,
    # however it is written, and putting it under "YOUR OWN RECORD"
    # would be saying it is there when it is not.
    missing = [entry for entry in questions if not entry.get("answerable")]
    if missing:
        lines.append("")
        lines.append("NO ANSWER EXISTS")
        lines.append("-" * len("NO ANSWER EXISTS"))
        lines.append(
            "These have no answer in your record, in your files, on the "
            "university website or anywhere else.  The assistant refuses "
            "them and says why -- and that is the correct answer."
        )
        lines.append("")
        for entry in missing:
            lines.append(f"  [{entry['id']}]  {entry['question']}")
            note = entry.get("notes") or ""
            if note:
                lines.extend(wrap(note))
            lines.append("")

    lines.append(FOOTER.rstrip())
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {OUT} ({len(questions)} questions)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
