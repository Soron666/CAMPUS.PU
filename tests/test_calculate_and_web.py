"""The arithmetic, the web search and the routing they depend on.

Three things are checked here, and they are checked together because
they are one chain: a question is routed to the right place, the
numbers are read out of the record, and the sum is made.

The rule the whole chain exists to keep is that **the arithmetic is made
in code**.  A model shown "3.00, 1.00, 3.00" and asked what the total
is will sometimes add them and sometimes not, and when it does it may
be wrong by a credit.  So the sum is made here and the result is handed
over.
"""

from __future__ import annotations

import datetime
import unittest

from campus_pu.calculate import (
    Calculation,
    calculate,
    wants_calculation,
)
from campus_pu.integrations.websearch import (
    question_is_external,
    search,
)
from campus_pu.personal import (
    _course_codes_in,
    _is_personal,
    _missing_fields,
    detect_topics,
)

#: The register of a student taking six courses.
REGISTER = [
    "No.: 1; Code: CSE401; Course Title: Software Engineering; Section: 19; "
    "Credit: 3.00; Faculty: sumaiyakarim; Semester: Fall-26",
    "No.: 2; Code: CSE402; Course Title: Software Engineering Laboratory; "
    "Section: 19; Credit: 1.00; Faculty: rasedulislam; Semester: Fall-26",
    "No.: 3; Code: CSE403; Course Title: Internet and Web Technologies; "
    "Section: 17; Credit: 3.00; Faculty: nayeemrahman; Semester: Fall-26",
    "No.: 4; Code: CSE437; Course Title: Machine Learning; Section: 19; "
    "Credit: 3.00; Faculty: nayeemrahman; Semester: Fall-26",
    "No.: 5; Code: CSE471; Course Title: Directed Research; Section: 17; "
    "Credit: 1.00; Faculty: mustafizurrahman; Semester: Fall-26",
    "No.: 6; Code: CSE491; Course Title: Capstone Design Project I; "
    "Section: 5; Credit: 2.00; Faculty: shahid; Semester: Fall-26",
]

#: The fee statement, with the thousands separators the university uses.
FEES = [
    "Statement Summary (Fall-26): Total Tuition and Other Fees, 35,100, Taka",
    "Statement Summary (Fall-26): Total Semester Waiver, 24,000, Taka",
    "Statement Summary (Fall-26): Total Dues, 6,000, Taka",
]

#: The profile, as SIMS prints it.
PROFILE = [
    "241000001: 3.63 (Rumana Haque, Registered, Spring-24, Fall-26, "
    "Bachelor of Science in Computer Science and Engineering, 13 credits, "
    "110 credits)",
]

#: Two rows of an exam routine.
DOCUMENT_ROWS = [
    "SL: 1; Date: 19 January 27 Tuesday; Course Code: CSE207; Section: 15; "
    "Time: 8:00 AM; Total Students: 31; Room: 307; Course Teacher: nayeemrahman",
    "SL: 2; Date: 19 January 27 Tuesday; Course Code: EEE311; Section: 15; "
    "Time: 9:30 AM; Total Students: 30; Room: 404; Course Teacher: nayeemrahman",
    "SL: 3; Date: 19 January 27 Tuesday; Course Code: EEE323; Section: 15; "
    "Time: 9:35 AM; Total Students: 47; Room: 307; Course Teacher: shahriarhossain",
]


class TestTheSumIsMadeInCode(unittest.TestCase):
    """The arithmetic is exact, and it is made here."""

    def _calculate(self, question: str, **kwargs) -> Calculation | None:
        options = {
            "register_rows": REGISTER,
            "fee_rows": FEES,
            "profile_values": PROFILE,
            "exam_rows": DOCUMENT_ROWS,
            "document_rows": DOCUMENT_ROWS,
            "today": datetime.date(2027, 1, 18),
        }
        options.update(kwargs)
        return calculate(question, **options)

    def test_the_total_of_the_register_is_exact(self):
        result = self._calculate("How many credits have I taken this semester?")
        self.assertIsNotNone(result)
        # 3 + 1 + 3 + 3 + 1 + 2
        self.assertIn("13.00", result.summary)
        self.assertIn("13.00", result.working)

    def test_the_credits_behind_the_degree_are_not_the_credits_of_this_semester(self):
        # The two are different numbers -- 110 and 13 -- and answering one
        # question with the other is a wrong answer that looks right.
        earned = self._calculate("How many credits have I earned?")
        self.assertIsNotNone(earned)
        self.assertIn("110", earned.summary)
        self.assertNotIn("13.00", earned.summary)

    def test_a_hypothetical_total_is_not_the_total_of_today(self):
        result = self._calculate(
            "If I take 3 more courses at 3 credits each, how many credits "
            "will I have?"
        )
        self.assertIsNotNone(result)
        self.assertIn("22.00", result.summary)
        self.assertIn("13.00", result.working)

    def test_the_largest_credit_is_found(self):
        result = self._calculate("Which of my courses carries the most credits?")
        self.assertIsNotNone(result)
        self.assertIn("CSE401", result.summary)

    def test_the_amount_owed_is_read_off_the_statement(self):
        result = self._calculate("How much do I owe the university?")
        self.assertIsNotNone(result)
        self.assertIn("6000", result.summary)
        # The fees total is a different number and must not be used.
        self.assertNotIn("35100", result.summary)

    def test_the_days_to_a_date_are_counted(self):
        result = self._calculate("How many days until my final exam?")
        self.assertIsNotNone(result)
        self.assertIn("1 day", result.summary)

    def test_a_sum_over_a_document_is_made(self):
        result = self._calculate(
            "Sum up the total students across the rows of the schedule I uploaded"
        )
        self.assertIsNotNone(result)
        # 31 + 30 + 47
        self.assertIn("108", result.summary)

    def test_the_teacher_with_the_most_rows_is_found(self):
        result = self._calculate(
            "Which teacher takes the most courses in my uploaded schedule?"
        )
        self.assertIsNotNone(result)
        self.assertIn("nayeemrahman", result.summary)

    def test_a_question_that_is_not_arithmetic_is_left_alone(self):
        self.assertIsNone(self._calculate("What is my CGPA?"))
        self.assertIsNone(self._calculate("What is the grading policy?"))

    def test_the_tester_knows_what_is_arithmetic(self):
        self.assertTrue(wants_calculation("How many credits have I earned?"))
        self.assertTrue(wants_calculation("Which teacher takes the most courses?"))
        self.assertFalse(wants_calculation("What is my CGPA?"))
        self.assertFalse(wants_calculation("What are the admission requirements?"))


class TestTheRecordRoutesTheQuestion(unittest.TestCase):
    """A question about the student reaches the student's own record."""

    def test_the_credit_question_is_a_record_question(self):
        self.assertIn("results", detect_topics("How many credits have I earned?"))

    def test_the_next_class_question_is_a_schedule_question(self):
        self.assertIn("schedule", detect_topics("When is my next class?"))

    def test_the_teacher_question_is_a_schedule_question(self):
        self.assertIn("schedule", detect_topics("Who teaches CSE401?"))

    def test_the_room_question_is_a_schedule_question(self):
        self.assertIn("schedule", detect_topics("Which room is my CSE402 class in?"))

    def test_classes_on_a_day_are_the_schedule_and_not_the_attendance(self):
        # "How many classes" is an attendance trigger, and SIMS has no
        # attendance page, so a question about the days of the week was
        # being answered from a page that does not exist.
        topics = detect_topics("How many classes do I have on Monday?")
        self.assertIn("schedule", topics)
        self.assertNotIn("attendance", topics)

    def test_classes_missed_are_still_the_attendance(self):
        self.assertIn("attendance", detect_topics("How many classes have I missed?"))

    def test_failing_a_course_is_a_rule_and_not_the_record(self):
        # The university decides what happens when a course is failed.
        # The student's record does not.
        self.assertFalse(_is_personal("What happens if I fail a course?"))
        self.assertIn("courses", detect_topics("What happens if I fail a course?"))

    def test_a_lower_case_course_code_is_still_a_course_code(self):
        self.assertEqual(_course_codes_in("what grade did i get in cse322"), {"CSE322"})

    def test_the_room_the_record_does_not_have_is_noted(self):
        rows = [
            type("Row", (), {"text": "Course: CSE402; Section: 19; Day: Saturday; "
                                     "Start: 20:35:00; End: 22:05:00; "
                                     "Faculty: rasedulislam"})(),
        ]
        missing = _missing_fields("Which room is my CSE402 class in?", rows)
        self.assertIn("room", missing)

    def test_the_room_the_record_has_is_not_reported_missing(self):
        rows = [
            type("Row", (), {"text": "Course: CSE403; Section: 17; Day: Friday; "
                                     "Room: 219; Faculty: nayeemrahman"})(),
        ]
        missing = _missing_fields("Which room is my CSE403 class in?", rows)
        self.assertNotIn("room", missing)


class TestTheWebIsOnlyAskedWhatItCanAnswer(unittest.TestCase):
    """The web answers the world; the university answers the university."""

    def test_a_question_about_the_university_is_not_external(self):
        self.assertFalse(
            question_is_external("What is the admission deadline for Presidency University?")
        )

    def test_a_question_about_the_student_is_not_external(self):
        self.assertFalse(question_is_external("What is my CGPA?"))

    def test_a_question_about_a_course_is_not_external(self):
        self.assertFalse(
            question_is_external("What are the requirements for CSE471 at Presidency University?")
        )

    def test_a_question_about_another_university_is_not_external(self):
        # This assistant is for one university, and it does not answer
        # for other institutions -- not even with a search.
        self.assertFalse(
            question_is_external("What are the fees of other private universities in Bangladesh?")
        )

    def test_a_gap_in_this_university_is_external(self):
        # The corpus comes first, and when it is silent the web is
        # asked to fill the hole.
        self.assertTrue(
            question_is_external(
                "What are the semester fees for the BSc in CSE?",
                gap=True,
            )
        )

    def test_a_gap_does_not_open_the_whole_web(self):
        # A gap is a gap in *this* university.  It does not make the
        # assistant a general search engine.
        self.assertFalse(
            question_is_external(
                "What are the fees of other private universities in Bangladesh?",
                gap=True,
            )
        )

    def test_an_empty_question_is_not_external(self):
        self.assertFalse(question_is_external(""))

    def test_a_failed_search_is_reported_as_a_failure(self):
        # A search that cannot be reached must not come back as an
        # empty-but-successful search: the difference between "the web
        # held nothing" and "the web was unreachable" is the difference
        # between an honest answer and a wrong one.
        result = search("")
        self.assertFalse(result.ok)
        self.assertTrue(result.error)


if __name__ == "__main__":
    unittest.main()
