"""The student's register, checked against the schedules they have.

A university publishes one schedule for everybody: an exam routine lists
EEE311 in section 15 and in section 16, and only one of them is the
student's.  SIMS knows which, and the routine says when and where.

The join is made in code, before the model is asked, and the tests here
check the three things it has to get right:

1. **The row that is the student's.**  The course is on the register and
   the section matches.
2. **The row that is nearly the student's.**  The same course in a
   section that is not theirs -- a fact about their course, not about
   them.
3. **The rows that are nobody's.**  The courses on the schedule that are
   not on the register at all.  This is the one that saves a student from
   the wrong answer: a student who uploads the EEE lab routine while
   their register is all CSE is told the routine is not theirs, rather
   than being handed a time and a room that belong to somebody else.
"""

from __future__ import annotations

import unittest

from campus_pu.crosscheck import (
    as_passage,
    mark,
    parse_row,
    parse_rows,
    register_codes,
    rows_from_chunks,
)
from campus_pu.personal import RegisteredCourse


class FakeChunk:
    """A chunk, with the three attributes the reader needs."""

    def __init__(self, title: str, text: str, authority: str = "official") -> None:
        self.title = title
        self.text = text
        self.authority = authority


def register(*pairs: tuple[str, str]) -> list[RegisteredCourse]:
    return [
        RegisteredCourse(code=code, section=section, title="", semester="Fall-26")
        for code, section in pairs
    ]


#: A row out of a PDF table, in the shape the loader produces.
ROW_EEE311_16 = (
    "SL: 2; Date: 19 January 27 Tuesday; Course Code: EEE311; Section: 16; "
    "Time: 2:15 PM - 3:45 PM; Total Students: 27; Room: 404; "
    "Course Teacher: rakibuddin"
)
ROW_CSE403_17 = (
    "SL: 1; Date: 19 January 27 Tuesday; Course Code: CSE403; Section: 17; "
    "Time: 3:50 PM - 5:20 PM; Total Students: 42; Room: 219; "
    "Course Teacher: nayeemrahman"
)


class TestParseRow(unittest.TestCase):
    """Reading a row out of a line of labelled values."""

    def test_the_code_and_the_section_are_read(self):
        row = parse_row(ROW_EEE311_16)
        self.assertIsNotNone(row)
        self.assertEqual(row.code, "EEE311")
        self.assertEqual(row.section, "16")

    def test_a_line_without_a_code_is_not_a_row(self):
        self.assertIsNone(parse_row("Date: 27 November; Time: 3:50 PM"))
        self.assertIsNone(parse_row(""))

    def test_the_sims_shape_is_read_too(self):
        row = parse_row("Course: CSE403; Section: 17; Day: Friday")
        self.assertIsNotNone(row)
        self.assertEqual(row.code, "CSE403")
        self.assertEqual(row.section, "17")

    def test_the_rows_of_a_block_are_read(self):
        rows = parse_rows(f"{ROW_EEE311_16}\n\n{ROW_CSE403_17}")
        self.assertEqual([row.code for row in rows], ["EEE311", "CSE403"])

    def test_the_same_row_twice_is_counted_once(self):
        rows = parse_rows(f"{ROW_EEE311_16}\n{ROW_EEE311_16}")
        self.assertEqual(len(rows), 1)


class TestTheSchedulesOwnSpelling(unittest.TestCase):
    """The shape the university's own final-exam schedule is written in.

    The published schedule writes the section as "Sec.: 19" -- with a
    full stop -- and not as "Section: 19".  A key that keeps the full
    stop matches nothing, so the row was read with **no section at all**:
    the join could not tell the student's own row from the same course
    in somebody else's section, and the student was quoted somebody
    else's date, room and teacher.
    """

    ROW_19 = (
        "No.: 42; Date: 18 January 27 Monday; Course Code: CSE401; Sec.: 19; "
        "Time: 10:30 AM - 12:30 PM; Adv. Std.: 23; Room: 215; "
        "Course Teacher: sumaiyakarim"
    )
    ROW_17 = (
        "No.: 2; Date: 4 January 27 Monday; Course Code: CSE437; Sec.: 17; "
        "Time: 8:00 AM - 10:00 AM; Adv. Std.: 40; Room: 219; "
        "Invigilator: shahriarhossain, rakibhassan; Course Teacher: shahriarhossain"
    )

    def test_the_section_is_read_through_the_full_stop(self):
        row = parse_row(self.ROW_19)
        self.assertIsNotNone(row)
        self.assertEqual(row.code, "CSE401")
        self.assertEqual(row.section, "19")

    def test_the_students_own_row_is_the_students_own_row(self):
        register = [RegisteredCourse(code="CSE401", section="19")]
        rows = mark(parse_rows(self.ROW_19), register)
        self.assertTrue(rows[0].mine)
        self.assertTrue(rows[0].on_register)

    def test_the_same_course_in_another_section_is_not_theirs(self):
        register = [RegisteredCourse(code="CSE437", section="19")]
        rows = mark(parse_rows(self.ROW_17), register)
        self.assertTrue(rows[0].on_register)
        self.assertFalse(rows[0].mine)

    def test_the_passage_says_which_row_is_theirs(self):
        register = [
            RegisteredCourse(code="CSE401", section="19"),
            RegisteredCourse(code="CSE437", section="19"),
        ]
        rows = mark(parse_rows(f"{self.ROW_19}\n\n{self.ROW_17}"), register)
        passage = as_passage(rows, register)
        self.assertIn("THIS ROW IS THE STUDENT'S -- CSE401, section 19", passage)
        self.assertIn("NOT the student's section -- CSE437, section 17", passage)


class TestTheJoin(unittest.TestCase):
    """The register against the schedules."""
    def setUp(self):
        self.chunks = [
            FakeChunk("LAB Exam routine", f"{ROW_EEE311_16}\n\n{ROW_CSE403_17}"),
        ]
        self.rows = rows_from_chunks(self.chunks)
        self.my_register = register(("CSE403", "17"), ("CSE401", "19"))

    def test_the_rows_are_read_out_of_the_index(self):
        self.assertEqual(len(self.rows), 2)

    def test_a_row_the_register_knows_is_marked_with_its_section(self):
        marked = mark(list(self.rows), self.my_register)
        by_code = {row.code: row for row in marked}
        self.assertEqual(by_code["CSE403"].register_section, "17")
        self.assertTrue(by_code["CSE403"].on_register)
        self.assertTrue(by_code["CSE403"].mine)

    def test_a_row_of_another_section_is_not_the_students(self):
        marked = mark(list(self.rows), self.my_register)
        by_code = {row.code: row for row in marked}
        self.assertEqual(by_code["EEE311"].register_section, "")
        self.assertFalse(by_code["EEE311"].on_register)
        self.assertFalse(by_code["EEE311"].mine)

    def test_the_register_codes_are_read(self):
        self.assertEqual(
            register_codes(self.my_register), ["CSE403", "CSE401"]
        )


class TestThePassage(unittest.TestCase):
    """The join, written out for the model to read."""

    def test_the_passage_says_which_rows_are_the_students(self):
        rows = mark(
            rows_from_chunks([FakeChunk("R", f"{ROW_CSE403_17}\n\n{ROW_EEE311_16}")]),
            register(("CSE403", "17")),
        )
        passage = as_passage(rows, register(("CSE403", "17")))
        self.assertIn("THIS ROW IS THE STUDENT'S", passage)
        self.assertIn("CSE403", passage)

    def test_the_passage_says_when_the_schedule_is_not_the_students(self):
        """The honest answer to the wrong routine.

        A student whose register is all CSE and whose uploaded routine is
        all EEE has to be told that the routine is not theirs.
        """

        rows = mark(
            rows_from_chunks([FakeChunk("LAB Exam routine", ROW_EEE311_16)]),
            register(("CSE403", "17")),
        )
        passage = as_passage(rows, register(("CSE403", "17")))
        self.assertIn("NOT on the student's register", passage)
        self.assertIn("EEE311", passage)
        self.assertNotIn("THIS ROW IS THE STUDENT'S", passage)

    def test_the_students_own_schedule_is_included(self):
        rows = mark(
            rows_from_chunks([FakeChunk("R", f"{ROW_CSE403_17}\n\n{ROW_EEE311_16}")]),
            register(("CSE403", "17")),
        )
        own = parse_row("Course: CSE403; Section: 17; Day: Friday")
        passage = as_passage(
            rows, register(("CSE403", "17")), own_rows=[own] if own else None
        )
        self.assertIn("own class", passage)
        self.assertIn("CSE403", passage)

    def test_the_rows_are_one_line_each(self):
        """A row the model can copy out word for word is not evidence.

        The raw row is "SL: 2; Date: ...; Course Code: EEE311; ...".
        The passage carries one line -- "EEE311, section 16, 2:15 PM -
        3:45 PM, Room 404" -- so the model has to turn it into an
        answer instead of copying it.
        """

        rows = mark(
            rows_from_chunks([FakeChunk("LAB Exam routine", ROW_EEE311_16)]),
            register(("CSE403", "17")),
        )
        passage = as_passage(rows, register(("CSE403", "17")))
        self.assertIn("2:15 PM - 3:45 PM", passage)
        self.assertIn("Room 404", passage)
        self.assertNotIn("Total Students", passage)

    def test_an_empty_register_gives_no_passage(self):
        self.assertEqual(as_passage([], []), "")


if __name__ == "__main__":
    unittest.main()
