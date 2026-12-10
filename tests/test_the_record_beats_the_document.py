"""The record beats the document.

The student uploaded an exam routine and asked "next exam".  The answer
said CSE403 was on **11 Dec. 26**, and the student sent their own admit
card: it says **18 Dec, 26**.  Both were true of their own time -- the
routine was a copy of the schedule, and the routine was older -- and the
answer gave the date of the older one.

So the join that decides which row is the student's own had to say
**which** row is current, and it did not.  The passage held the
document's row and the record's row and said nothing about which was
which, and the model took the one the passage called "THIS ROW IS THE
STUDENT'S" -- which was the document's.

The rule this file pins down:

  * the **record** is read now and a **document** is a copy made
    earlier, so when the two say different things about the same exam
    the record is the one to believe -- an exam can be moved;
  * the row the passage calls the student's own is therefore the
    record's row, and the document's row is named as an older copy;
  * two rows that do not name a day are never called different, and two
    spellings of one day ("4 January 27" and "4 Jan 27") are one day.

Run:
    python run_tests.py
"""

from __future__ import annotations

import unittest

from campus_pu.crosscheck import (
    as_passage,
    mark,
    parse_record_rows,
    parse_row,
    rows_from_chunks,
)
from campus_pu.personal import RegisteredCourse


class FakeChunk:
    """A chunk, with the three attributes the reader needs."""

    def __init__(self, title: str, text: str, authority: str = "official") -> None:
        self.title = title
        self.text = text
        self.authority = authority


#: The row out of the uploaded routine.  This is a copy of the
#: schedule, and it is the copy the answer was wrong about.
ROW_THE_OLD_ROUTINE = (
    "No.: 33; Date: 11 Dec. 26 2026; Course Code: CSE403; Sec.: 17; "
    "Time: 8:00 AM - 10:00 AM; Adv. Std.: 20; Room: 614; "
    "Invigilator: shasanul, owaliur; Course Teacher: shasanul"
)

#: The row out of the student's own record, read from SIMS.  This is
#: the copy that is current.
ROW_THE_RECORD = (
    "Course: CSE403; Section: 17; Day: Friday; date: 18 Dec, 26; "
    "Start: 08:00 am; End: 10:00 am; Room: 614; Campus: Gulshan; "
    "Faculty: shasanul; Semester: Fall-26"
)

#: The row out of the record that is the *class* and not the exam.  It
#: is the same course in the same section, and it names no day.
ROW_THE_CLASS = (
    "Course: CSE403; Section: 17; Day: Friday; Start: 15:50:00; "
    "End: 17:30:00; Room: 701; Campus: Gulshan; Faculty: shasanul; "
    "Semester: Fall-26"
)


def register(*pairs: tuple[str, str]) -> list[RegisteredCourse]:
    return [
        RegisteredCourse(code=code, section=section, title="", semester="Fall-26")
        for code, section in pairs
    ]


def the_passage(record_rows=None) -> str:
    """The cross-check passage, for one document row and one record."""

    rows = mark(
        rows_from_chunks([FakeChunk("LAB Exam routine cse", ROW_THE_OLD_ROUTINE)]),
        register(("CSE403", "17")),
    )
    return as_passage(
        rows,
        register(("CSE403", "17")),
        record_rows=record_rows,
    )


class TestTheRecordBeatsTheDocument(unittest.TestCase):
    """The date that is current is the date the answer must give."""

    def setUp(self):
        self.record = parse_record_rows([ROW_THE_RECORD])
        self.passage = the_passage(self.record)

    def test_the_row_the_passage_calls_the_students_own_is_the_records_row(self):
        """The line the model reads as the answer must be the record's."""

        self.assertIn(
            "THIS ROW IS THE STUDENT'S -- CSE403, section 17: 18 Dec, 26",
            self.passage,
        )
        self.assertIn("from their own record, read now", self.passage)
        self.assertIn("18 Dec, 26", self.passage)

    def test_the_older_copy_is_named_and_not_given_as_the_answer(self):
        """The document's date is still said -- as the older copy's."""

        self.assertIn(
            "AN OLDER COPY OF A DOCUMENT SAYS OTHERWISE",
            self.passage,
        )
        self.assertIn("11 Dec. 26 2026", self.passage)

    def test_the_older_copies_date_is_not_called_the_students_own(self):
        """Only one row may be called the student's own, and it is not
        the document's."""

        own = [
            line
            for line in self.passage.splitlines()
            if line.startswith("THIS ROW IS THE STUDENT'S")
        ]
        self.assertEqual(len(own), 1)
        self.assertNotIn("11 Dec", own[0])
        self.assertIn("18 Dec", own[0])

    def test_the_passage_says_which_one_to_believe(self):
        """The model is told, not left to work it out."""

        self.assertIn("the one to believe", self.passage)


class TestTheDaysAreComparedAsDays(unittest.TestCase):
    """Two spellings of one day are one day."""

    def test_the_same_day_written_two_ways_is_the_same_day(self):
        """The document says "4 January 27" and the record says "4 Jan
        27", and those are one day, not two."""

        document = parse_row(
            "Course Code: CSE437; Sec.: 17; Date: 4 January 27 Monday; "
            "Time: 8:00 AM - 10:00 AM; Room: 219"
        )
        record = parse_record_rows(
            [
                "Course: CSE437; Section: 17; Day: Monday; date: 4 Jan 27; "
                "Start: 08:00 am; End: 10:00 am; Room: 219"
            ]
        )
        rows = mark(
            rows_from_chunks([FakeChunk("R", document.text if document else "")]),
            register(("CSE437", "17")),
        )
        passage = as_passage(rows, register(("CSE437", "17")), record_rows=record)
        self.assertNotIn("AN OLDER COPY", passage)
        self.assertIn("THIS ROW IS THE STUDENT'S -- CSE437", passage)


class TestTheRowsThatNameNoDay(unittest.TestCase):
    """A row that names no day is never called different from another."""

    def test_a_class_row_is_not_called_an_older_copy(self):
        """The class of a course and the exam of a course are both in
        the record, and only one of them names a day."""

        rows = mark(
            rows_from_chunks([FakeChunk("LAB Exam routine cse", ROW_THE_OLD_ROUTINE)]),
            register(("CSE403", "17")),
        )
        passage = as_passage(
            rows,
            register(("CSE403", "17")),
            record_rows=parse_record_rows([ROW_THE_CLASS]),
        )
        self.assertNotIn("AN OLDER COPY", passage)
        self.assertIn("THIS ROW IS THE STUDENT'S -- CSE403, section 17", passage)

    def test_a_document_with_no_record_row_is_left_alone(self):
        """Nothing to compare against means nothing changes."""

        passage = the_passage()
        self.assertIn("THIS ROW IS THE STUDENT'S -- CSE403, section 17", passage)
        self.assertNotIn("AN OLDER COPY", passage)


class TestTheRowsOfTheRecord(unittest.TestCase):
    """Reading the record's own rows."""

    def test_the_record_row_is_read(self):
        rows = parse_record_rows([ROW_THE_RECORD])
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].code, "CSE403")
        self.assertEqual(rows[0].section, "17")
        self.assertEqual(rows[0].fields.get("date"), "18 Dec, 26")
        self.assertEqual(rows[0].fields.get("room"), "614")

    def test_the_class_row_does_not_hide_the_exam_row(self):
        """Both are in the record, and the exam is the one that is kept."""

        rows = parse_record_rows([ROW_THE_CLASS, ROW_THE_RECORD])
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].fields.get("date"), "18 Dec, 26")

    def test_a_label_that_is_not_a_row_is_skipped(self):
        self.assertEqual(parse_record_rows(["", "Nothing here"]), [])


class TestTheNextExamIsNamed(unittest.TestCase):
    """The next exam is named in the passage, in code.

    The model is told the day it is, and a model is good at reading a
    date -- but when the question is "next exam" it takes the **first**
    row it is given, and the first row of a schedule is the first row of
    the document, which is often an exam that has already been.  So the
    next one is named here, where it is known.

    The years here are far away on purpose: a test that depends on the
    day it is run is a test that breaks on a Friday.
    """

    #: The exam that is still to come.
    THE_FUTURE = (
        "Course: CSE403; Section: 17; Day: Monday; date: 18 Dec, 39; "
        "Start: 08:00 am; End: 10:00 am; Room: 614; Campus: Gulshan; "
        "Faculty: shasanul"
    )
    #: Another exam on the same day, later.
    THE_LATER = (
        "Course: CSE401; Section: 19; Day: Monday; date: 18 Dec, 39; "
        "Start: 10:30 am; End: 12:30 pm; Room: 324; Campus: Gulshan; "
        "Faculty: sumayiar"
    )
    #: An exam that has already been.
    THE_PAST = (
        "Course: CSE402; Section: 17; Day: Friday; date: 4 Dec, 20; "
        "Start: 08:00 am; End: 10:00 am; Room: 502; Campus: Gulshan; "
        "Faculty: mustafa"
    )
    #: The uploaded routine, with a date that is still to come.
    THE_OLD_ROUTINE = (
        "No.: 33; Date: 11 Dec. 39 2039; Course Code: CSE403; Sec.: 17; "
        "Time: 8:00 AM - 10:00 AM; Adv. Std.: 20; Room: 614; "
        "Invigilator: shasanul, owaliur; Course Teacher: shasanul"
    )

    def passage(self, document_rows, record_rows) -> str:
        courses = register(("CSE403", "17"), ("CSE401", "19"), ("CSE402", "17"))
        rows = mark(
            rows_from_chunks(
                [FakeChunk("a schedule", text) for text in document_rows]
            ),
            courses,
        )
        return as_passage(
            rows, courses, record_rows=parse_record_rows(record_rows)
        )

    def test_the_next_exam_is_named(self):
        passage = self.passage([self.THE_OLD_ROUTINE], [self.THE_FUTURE])
        self.assertIn("THE NEXT EXAM -- CSE403, section 17", passage)
        self.assertIn("18 Dec, 39", passage)

    def test_two_exams_on_one_day_are_ordered_by_the_hour(self):
        passage = self.passage(
            [self.THE_OLD_ROUTINE], [self.THE_FUTURE, self.THE_LATER]
        )
        self.assertIn("THE NEXT EXAM -- CSE403, section 17", passage)
        self.assertIn("AND ON THE SAME DAY -- CSE401, section 19", passage)
        self.assertLess(
            passage.index("THE NEXT EXAM -- CSE403"),
            passage.index("AND ON THE SAME DAY -- CSE401"),
        )

    def test_an_exam_that_has_been_is_marked(self):
        passage = self.passage([self.THE_PAST], [])
        self.assertIn("(this one has already been)", passage)
        self.assertNotIn("THE NEXT EXAM", passage)

    def test_the_next_exam_is_named_without_a_record(self):
        passage = self.passage([self.THE_OLD_ROUTINE], [])
        self.assertIn("THE NEXT EXAM -- CSE403, section 17", passage)

    def test_the_record_is_the_truth_about_the_next_one(self):
        """The document's date is the older one, so it is not the next."""

        passage = self.passage([self.THE_OLD_ROUTINE], [self.THE_FUTURE])
        self.assertIn("THE NEXT EXAM -- CSE403, section 17: 18 Dec, 39", passage)


if __name__ == "__main__":
    unittest.main()
