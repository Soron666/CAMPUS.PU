"""Add the questions the student asked for to the catalogue.

The catalogue is the inventory of the question space, so a question that
turned out to be asked -- and that the assistant now answers -- belongs
in it.  These are the questions of this round:

* the exam schedules, which were confused with one another (the written
  schedule was called "LAB Exam routine CSE", so a theory question was
  answered with the laboratory rows);
* the messages of the university groups, which were answered from the
  internet;
* "what have I missed?", which was answered with a bare "not in your
  record" instead of saying which page is missing.

Run from the project root:

    python diagnostics/add_questions.py
"""

from __future__ import annotations

import json
from pathlib import Path

CATALOGUE = Path("benchmark/student_questions.json")

NEW = [
    {
        "id": "R039",
        "question": "my theory exam schedule",
        "answerable": True,
        "category": "record.exam",
        "source": "document",
        "language": "en",
        "expected_keywords": ["18 Dec"],
        "notes": "The written (theory) schedule, not the laboratory one.  The two "
        "say almost the same words, and the question was answered with the "
        "laboratory date, the laboratory room and the laboratory teacher.",
    },
    {
        "id": "R040",
        "question": "theory final",
        "answerable": True,
        "category": "format.fragment",
        "source": "document",
        "language": "en",
        "expected_keywords": [],
        "notes": "Two words and no question word.  It used to be refused, because "
        "nothing in the corpus matched the two words together.",
    },
    {
        "id": "R041",
        "question": "when is my final exam",
        "answerable": True,
        "category": "record.exam",
        "source": "document",
        "language": "en",
        "expected_keywords": [],
        "notes": "The final examination is in December; the laboratory examination "
        "is on 27 November.  The answer has to be the first one.",
    },
    {
        "id": "R042",
        "question": "my lab exam routine",
        "answerable": True,
        "category": "record.exam",
        "source": "document",
        "language": "en",
        "expected_keywords": ["27 November"],
        "notes": "The laboratory schedule -- the other one.",
    },
    {
        "id": "R043",
        "question": "what have I missed?",
        "answerable": True,
        "category": "record.attendance",
        "source": "record",
        "language": "en",
        "expected_keywords": ["attendance page"],
        "notes": "The record has no attendance page and Google Classroom is not "
        "connected, so the answer says which page is missing and what to "
        "connect -- it is not a bare refusal.",
    },
    {
        "id": "R044",
        "question": "which assignments have I missed?",
        "answerable": True,
        "category": "record.coursework",
        "source": "record",
        "language": "en",
        "expected_keywords": ["classroom"],
        "notes": "The coursework is in Google Classroom, which is not connected.",
    },
    {
        "id": "R045",
        "question": "what is the latest on WhatsApp?",
        "answerable": True,
        "category": "record.messages",
        "source": "record",
        "language": "en",
        "expected_keywords": [],
        "notes": "Answered from the linked phone -- and never from the web, "
        "which used to answer it with Meta's blog about WhatsApp's new "
        "features.",
    },
    {
        "id": "R046",
        "question": "any new message in the CSE group?",
        "answerable": True,
        "category": "record.messages",
        "source": "record",
        "language": "en",
        "expected_keywords": [],
        "notes": "A question about a group is a question about the student's own "
        "phone, even when it does not say WhatsApp.  It was answered with the "
        "Canadian Securities Exchange.",
    },
    {
        "id": "R047",
        "question": "How much have I missed so far? also shows unread whatsapp group messages",
        "answerable": True,
        "category": "format.multipart",
        "source": "record",
        "language": "en",
        "expected_keywords": [],
        "notes": "Two questions in one: what was missed, and the unread messages "
        "of the groups.  Both parts have to be answered -- the record's gap "
        "and the messages of the phone.",
    },
    {
        "id": "R048",
        "question": "which groups am I in?",
        "answerable": True,
        "category": "record.messages",
        "source": "record",
        "language": "en",
        "expected_keywords": [],
        "notes": "The groups of the linked phone, with their names -- including "
        "the ones that have not said anything, which no list built from the "
        "messages could hold.",
    },
    {
        "id": "R049",
        "question": "what are my unread whatsapp messages?",
        "answerable": True,
        "category": "record.messages",
        "source": "record",
        "language": "en",
        "expected_keywords": [],
        "notes": "The newest messages of the student's groups, which are the "
        "unread ones, with the time they were sent.",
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
