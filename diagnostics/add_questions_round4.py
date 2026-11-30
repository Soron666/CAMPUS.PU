"""Add the questions of the transcript to the catalogue.

Eight questions were asked in one sitting and eight of them came back
wrong.  They belong in the catalogue for the same reason every other
question is in it: the catalogue is the inventory of the question
space, and a question that turned out to be asked -- and that the
assistant now answers -- is part of it.

The questions, and what each of them caught:

* the fee question, which two official pages answered with two
  different totals;
* the Bangla question, which was answered with the **laboratory** date;
* the three fragments ("theory", "only 18", "only for my courses"),
  which named no schedule and were answered with the wrong one;
* the request for the routine, which was answered with every student's
  rows and not the student's own;
* the question about a course code, which was refused with "I could not
  find that in your own record".

Run from the project root:

    python diagnostics/add_questions_round4.py
"""

from __future__ import annotations

import json
from pathlib import Path

CATALOGUE = Path("benchmark/student_questions.json")

NEW = [
    {
        "id": "R050",
        "question": "What is the tuition fee for the BSc in CSE programme?",
        "answerable": True,
        "category": "fees",
        "source": "corpus",
        "language": "en",
        "expected_keywords": ["7,47,800"],
        "notes": "Two pages of the university give two totals: the admissions "
        "pages, the academic calendar and the CSE department's fee page give "
        "7,47,800, and the CSE department's 'Programs Offering' page gives "
        "7,29,800.  The answer gives the figure the university publishes and "
        "names the page that differs.",
    },
    {
        "id": "R051",
        "question": "আমার ফাইনাল পরীক্ষার তারিখ কবে?",
        "answerable": True,
        "category": "format.bangla",
        "source": "document",
        "language": "bn",
        "expected_keywords": [],
        "notes": "The written examination, in December -- not the laboratory "
        "one on 27 November, which is what a Bangla question used to be "
        "answered with, because the kind of schedule was read in English only.",
    },
    {
        "id": "R052",
        "question": "theory",
        "answerable": True,
        "category": "format.fragment",
        "source": "document",
        "language": "en",
        "expected_keywords": ["18 Dec"],
        "notes": "One word.  It names the written schedule, and the answer is "
        "the student's own row of it.",
    },
    {
        "id": "R053",
        "question": "only 18",
        "answerable": True,
        "category": "format.fragment",
        "source": "document",
        "language": "en",
        "expected_keywords": ["18 Dec"],
        "notes": "Two words, continuing the schedule question: the rows of the "
        "18th.  It was searched on the open web and answered with adult "
        "video directories.",
    },
    {
        "id": "R054",
        "question": "give me theory exam routine",
        "answerable": True,
        "category": "record.exam",
        "source": "document",
        "language": "en",
        "expected_keywords": ["CSE401"],
        "notes": "The routine of the student's own programme: their rows and "
        "not the hundred other rows of the same table.",
    },
    {
        "id": "R055",
        "question": "only for my courses",
        "answerable": True,
        "category": "format.fragment",
        "source": "document",
        "language": "en",
        "expected_keywords": ["CSE401"],
        "notes": "A follow-up that names no schedule: the kind is taken from "
        "the turn before, and the rows are the student's own.",
    },
    {
        "id": "R056",
        "question": "I want theory",
        "answerable": True,
        "category": "format.fragment",
        "source": "document",
        "language": "en",
        "expected_keywords": ["CSE401"],
        "notes": "The word 'theory' on its own is the written schedule, so the "
        "answer is the student's own row of it.",
    },
    {
        "id": "R057",
        "question": "I dont have ENG 105",
        "answerable": True,
        "category": "record.courses",
        "source": "record",
        "language": "en",
        "expected_keywords": ["ENG 105"],
        "notes": "A course code and nothing else.  The register is what "
        "answers it -- which courses the student has, and which one this is "
        "not.",
    },
]


def main() -> int:
    data = json.loads(CATALOGUE.read_text(encoding="utf-8"))
    questions = data["questions"]
    known = {entry["id"] for entry in questions}
    known_text = {entry["question"].strip().lower() for entry in questions}

    added = 0
    for entry in NEW:
        if entry["id"] in known or entry["question"].strip().lower() in known_text:
            continue
        questions.append(entry)
        added += 1

    data["notes"] = list(data.get("notes") or [])
    CATALOGUE.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    answerable = sum(1 for entry in questions if entry.get("answerable"))
    print(f"{added} question(s) added; {len(questions)} in all, "
          f"{answerable} answerable, {len(questions) - answerable} honest refusals.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
