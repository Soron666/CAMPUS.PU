"""A lecture is not an assignment, and a correction is not a question.

"What assignments do I have?" came back with fifteen things, and
twelve of them were lectures: "Lecture Slide 1", "CSE437 Course
Outline", "Class recording from 22 November 2026".  The student said
the only thing that needed saying: *"this are lectures not
assignment"*.

And that correction was refused with *"I could not find that in the
Presidency University documents I have"* -- the one answer that helps
nobody.

So two things are tested here:

* **the kinds of work** -- Google says what kind a piece of coursework
  is, and a material is not an assignment;
* **the correction** -- it names a word of the last answer and denies
  it, and it is the last question asked again.  It is narrow on
  purpose: "I do not have assignment 1" is a new question.
"""

from __future__ import annotations

import unittest

from campus_pu.commands import Records, _assignments, _classrooms, _every_assignment
from campus_pu.commands import is_assignment
from campus_pu.conversation import is_correction

CLASSROOM = {
    "id": "1",
    "name": "263 CSE437.19 Machine Learning",
    "section": "19",
    "teacher": "nayeemrahman",
    "assignments": [
        {"title": "CSE437 Course Outline", "type": "MATERIAL", "state": "PUBLISHED"},
        {
            "title": "Class recording from 22 November 2026",
            "type": "MATERIAL",
            "state": "PUBLISHED",
        },
        {"title": "Lecture Slide 1", "type": "MATERIAL", "state": "PUBLISHED"},
        {"title": "Lecture Slide 2", "type": "MATERIAL", "state": "PUBLISHED"},
        {
            "title": "Mid Exam Makeup Assignment [Only for students with less than 15 marks]",
            "type": "ASSIGNMENT",
            "state": "CREATED",
            "due": "2026-12-12",
        },
        {
            "title": "Assignment 1",
            "type": "ASSIGNMENT",
            "state": "CREATED",
            "due": "2026-12-12",
        },
    ],
}


class TestALectureIsNotAnAssignment(unittest.TestCase):
    def test_google_says_what_kind_a_thing_is(self):
        self.assertTrue(is_assignment({"type": "ASSIGNMENT", "title": "Assignment 1"}))
        self.assertTrue(is_assignment({"type": "QUESTION", "title": "Quiz 2"}))
        self.assertFalse(is_assignment({"type": "MATERIAL", "title": "Lecture Slide 1"}))

    def test_the_title_says_it_too_when_google_does_not(self):
        self.assertFalse(is_assignment({"type": "", "title": "CSE437 Course Outline"}))
        self.assertFalse(
            is_assignment({"type": "", "title": "Class recording from 22 November 2026"})
        )
        self.assertFalse(is_assignment({"type": "", "title": "Lecture Slide 4 and 5"}))
        self.assertTrue(
            is_assignment(
                {"type": "", "title": "Assignment 1 (Basic Assembly)", "due": ""}
            )
        )

    def test_the_list_leaves_the_lectures_out(self):
        works = _every_assignment([CLASSROOM])
        titles = [work["title"] for work in works]
        self.assertEqual(len(titles), 2)
        self.assertTrue(any("Mid Exam Makeup" in title for title in titles))

    def test_the_answer_lists_only_assignments(self):
        records = Records(courses=[CLASSROOM])
        answer = _assignments(records)
        self.assertIn("Mid Exam Makeup Assignment", answer.text)
        self.assertNotIn("Lecture Slide", answer.text)
        self.assertNotIn("Course Outline", answer.text)
        self.assertNotIn("Class recording", answer.text)
        self.assertIn("2 assignment(s)", answer.text)

    def test_the_classroom_count_is_of_assignments(self):
        records = Records(courses=[CLASSROOM])
        answer = _classrooms(records)
        self.assertIn("2 assignments", answer.text)


class TestACorrectionIsNotAQuestion(unittest.TestCase):
    PREVIOUS_QUESTION = "What assignments do I have?"
    PREVIOUS_ANSWER = (
        "Here are the 15 assignment(s) in your classrooms:\n"
        "- CSE437 Course Outline -- 263 CSE437.19 Machine Learning, "
        "due no date -- not turned in\n"
        "- Lecture Slide 1 -- 263 CSE403.17 Internet and Web Technologies, "
        "due no date -- not turned in\n"
        "- Mid Exam Makeup Assignment -- 263 CSE437.19 Machine Learning, "
        "due Dec 12, 6:00 AM -- not turned in"
    )

    def correction(self, text: str) -> bool:
        return is_correction(text, self.PREVIOUS_QUESTION, self.PREVIOUS_ANSWER)

    def test_the_correction_the_student_typed(self):
        self.assertTrue(self.correction("this are lectures not assignment"))
        self.assertTrue(self.correction("these are lectures not assignments"))
        self.assertTrue(self.correction("no these are not assignments"))

    def test_a_complaint_is_a_correction_on_its_own(self):
        self.assertTrue(self.correction("this is wrong"))
        self.assertTrue(self.correction("that is not right"))
        self.assertTrue(self.correction("incorrect"))

    def test_a_new_question_is_not_a_correction(self):
        for text in (
            "when is my next exam",
            "what is my cgpa",
            "tell me the fee",
            "my exam syllabus",
        ):
            self.assertFalse(self.correction(text), text)

    def test_a_denial_of_another_word_is_a_new_question(self):
        """"I do not have assignment 1" denies "have", not "assignment"."""

        self.assertFalse(self.correction("I do not have assignment 1"))

    def test_a_question_is_never_a_correction(self):
        self.assertFalse(self.correction("is my cgpa wrong?"))

    def test_a_long_message_is_not_a_correction(self):
        long_text = " ".join(["not assignments"] * 10)
        self.assertFalse(self.correction(long_text))


if __name__ == "__main__":
    unittest.main()
