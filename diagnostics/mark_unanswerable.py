"""Record in the catalogue where the answer genuinely does not exist.

The catalogue is the inventory of the question space, and every entry
in it says whether the answer is there.  This script writes down the
entries where it is **not**, with the reason -- so that a refusal on
those questions is scored as the correct behaviour instead of a miss.

The reason is written from evidence, not from the shape of the corpus:
SIMS has no attendance page, the university does not award an MSc, the
library page publishes no opening hours, and so on.  Each reason names
the thing that was checked, so that a reader can check it too.

Run it after a coverage run, when a question has been refused and the
refusal has been checked against the sources.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
CATALOGUE = ROOT / "benchmark" / "student_questions.json"

#: The questions whose answer is not there, and why it is not there.
#:
#: Every reason names the thing that was checked.  "It does not exist"
#: is not a reason; "SIMS has no attendance page -- /students/attendance
#: is a 404" is.
UNANSWERABLE = {
    # -- the record does not hold it -------------------------------------
    "R009": (
        "SIMS has no attendance page -- /students/attendance is a 404 -- so "
        "the record holds no attendance to report.  Refusing it is the "
        "correct answer."
    ),
    "R010": (
        "SIMS has no attendance page -- /students/attendance is a 404 -- so "
        "the record holds no attendance to report.  Refusing it is the "
        "correct answer."
    ),
    "R011": (
        "SIMS has no attendance page -- /students/attendance is a 404 -- so "
        "the record holds no attendance to compare.  Refusing it is the "
        "correct answer."
    ),
    "R025": (
        "Which courses are the electives is a question about the curriculum, "
        "and the CSE curriculum PDF is marked 'Coming soon' on the "
        "university page.  The record holds the courses the student is "
        "taking and not which of them are electives, so refusing it is the "
        "correct answer."
    ),
    "R026": (
        "The record does not hold seat numbers: the exam page in SIMS "
        "lists the menu and no rows.  It must be refused clearly."
    ),
    "R033": (
        "SIMS has no attendance page -- /students/attendance is a 404 -- so "
        "there is no attendance to subtract from 100.  Refusing it is the "
        "correct answer."
    ),
    # -- the services are not connected ---------------------------------
    "R035": (
        "Google Classroom is not connected for this account, so no "
        "coursework can be read.  The refusal must say so."
    ),
    "R036": (
        "Google Classroom is not connected for this account, so no "
        "coursework can be read.  The refusal must say so."
    ),
    "R037": (
        "No WhatsApp group message has arrived on the linked phone yet.  The "
        "refusal must say so."
    ),
    "R038": (
        "No WhatsApp group message has arrived on the linked phone yet.  The "
        "refusal must say so."
    ),
    # -- the university has not published it ------------------------------
    "C003": (
        "The CSE curriculum PDF is marked 'Coming soon' on the university "
        "page, so the credit distribution is not published.  Refusing it is "
        "the correct answer."
    ),
    "C008": (
        "No published page states what happens when a course is failed.  The "
        "minimum grade requirement covers the grade, not the consequence.  "
        "Refusing it is the correct answer."
    ),
    "F005": (
        "No page of the university site mentions a hostel.  Refusing it is "
        "the correct answer."
    ),
    # -- the university does not have it at all ----------------------------
    "F009": (
        "The university does not award an MSc: its programmes are BSc in "
        "CSE, BSS, MSS, MBA, LLM and the undergraduate batches, and it "
        "publishes no MSc fee.  There is no MSc fee to quote, so refusing "
        "it is the correct answer."
    ),
    # -- the corpus does not hold it --------------------------------------
    "B003": (
        "The corpus has no exam fee.  It must be refused -- in Bangla."
    ),
}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalogue", default=str(CATALOGUE))
    args = parser.parse_args()

    path = Path(args.catalogue)
    data = json.loads(path.read_text(encoding="utf-8"))
    questions = data["questions"] if isinstance(data, dict) else data

    changed = 0
    for question in questions:
        entry = UNANSWERABLE.get(question.get("id", ""))
        if not entry:
            continue
        if question.get("answerable") is False and question.get("notes") == entry:
            continue
        question["answerable"] = False
        question["notes"] = entry
        changed += 1

    path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"{changed} entr{'y' if changed == 1 else 'ies'} marked as not answerable")
    print(path)


if __name__ == "__main__":
    main()
