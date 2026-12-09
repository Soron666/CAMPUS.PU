"""Correct the catalogue where the sources turned out to differ.

Three entries were marked "the answer is not there" on the strength of
what one page said, and the corpus turned out to hold it somewhere
else:

* **C005, the library hours.**  The Office of the Library page says
  materials must be returned "during working hours" without saying
  when those are -- but the Modern Library page publishes "Access
  thousands of books, journals and digital resources **24/7**", which
  is the access hours.  The answer gives the 24/7 and names what is
  not published.
* **C007, the grading policy.**  /about/policies lists policy titles
  and no text, so there is no full policy -- but the admissions page
  publishes the one rule that governs grades ("The general requirement
  for accepting a course is B or above"), and that is the answer.
* **D008, the admission deadline.**  No deadline *date* is published,
  but the corpus publishes the status ("Admission for Spring 2027 is
  currently open"), and the question is whether admission is open.

And one entry was put in the wrong place:

* **D007, the latest circular.**  It was filed as a *web* question on
  the theory that the newest thing on the website may not be in the
  corpus yet.  The university publishes its notices in the corpus
  (the Notices & Events pages), so it is a corpus question -- and the
  word the student uses, "circular", is the word the university uses
  for "notice".

And the expected **words** of three entries were wrong, which is the
same kind of mistake: the catalogue has to say what the source says.

* **R001, R002, R003, the CGPA.**  The expected word was "3.63".  The
  record says "3.6": SIMS prints the CGPA to one decimal place
  ("241000001: 3.6"), and the assistant answered "3.6" because that
  is what the record holds.  A catalogue that expects a figure the
  record does not hold scores a faithful answer as a miss.
"""

from __future__ import annotations

import json
from pathlib import Path

CATALOGUE = Path(__file__).resolve().parent.parent / "benchmark" / "student_questions.json"

FIXES = {
    "D007": {
        "source": "corpus",
        "notes": (
            "The university publishes its notices in the corpus (the Notices "
            "& Events pages), so this is a corpus question.  The word the "
            "student uses -- circular -- is the word the university uses for "
            "notice."
        ),
    },
    "D008": {
        "answerable": True,
        "expected_keywords": ["open"],
        "notes": (
            "The corpus publishes the admission status (Admission for Spring "
            "2027 is currently open).  It does not publish a deadline *date*, "
            "so the answer says that in one line and gives the status that "
            "is published."
        ),
    },
    "C005": {
        "answerable": True,
        "expected_keywords": ["24/7"],
        "notes": (
            "The Modern Library page publishes 'Access thousands of books, "
            "journals and digital resources 24/7' -- that is the access "
            "hours.  The Office of the Library page says materials must be "
            "returned 'during working hours' without saying when those are, "
            "so the answer gives the 24/7 and names what is not published."
        ),
    },
    "C007": {
        "answerable": True,
        "notes": (
            "/about/policies lists policy titles and no text, so there is no "
            "full grading policy -- but the admissions page publishes the one "
            "rule that governs grades ('The general requirement for "
            "accepting a course is B or above'), and that is the answer.  A "
            "refusal would be refusing a rule the university does publish."
        ),
    },
    "W002": {
        "answerable": True,
        "notes": (
            "The corpus publishes the Programming Club and its workshops, but "
            "no contest and no winner.  The open web holds the winner of the "
            "CSE Carnival -- an inter-university contest -- so the answer "
            "comes from outside the university, labelled E, and it has to say "
            "so."
        ),
    },
    "R001": {"expected_keywords": ["3.6"]},
    "R002": {"expected_keywords": ["3.6"]},
    "R003": {"expected_keywords": ["3.6"]},
    "R021": {
        "answerable": True,
        "notes": (
            "The SIMS exam page is a menu, but the student's own uploaded "
            "exam routine holds the rooms -- 'CSE402, Section 19, Room 512' "
            "-- and the answer is read out of the student's own document."
        ),
    },
    "R022": {
        "answerable": True,
        "notes": (
            "The SIMS exam page is a menu, but the student's own uploaded "
            "exam routine names the invigilator -- 'Invigilator: nayeemrahman, "
            "asifiqbal' -- so the answer is read out of the student's own "
            "document."
        ),
    },
    "R029": {
        "answerable": True,
        "notes": (
            "The record holds the waiver: the semester statement shows "
            "'Total Semester Waiver: 24,000 Taka' and the condition it was "
            "granted under ('Less 100.00% Tuition Waiver')."
        ),
    },
}


def main() -> None:
    data = json.loads(CATALOGUE.read_text(encoding="utf-8"))
    changed = 0
    for question in data["questions"]:
        fix = FIXES.get(question.get("id", ""))
        if not fix:
            continue
        if question != {**question, **fix}:
            question.update(fix)
            changed += 1
    CATALOGUE.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    questions = data["questions"]
    answerable = sum(1 for q in questions if q.get("answerable"))
    print(f"{changed} entries corrected")
    print(
        f"{len(questions)} questions: {answerable} answerable, "
        f"{len(questions) - answerable} with no answer to give"
    )


if __name__ == "__main__":
    main()
