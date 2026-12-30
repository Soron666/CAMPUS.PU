"""Which door a question goes through.

The assistant has three: the corpus (the university's own documents, and
the open web for the world), the record (the signed-in student), and the
redirect (for a question that is about none of them).

A question used to fall into the wrong one: "write me a poem about the
rain" contains the word "me", and the word made it a question about the
student's record.  The answer came back "I could not find that in your
own record", which is a true sentence about a poem.
"""

from __future__ import annotations

import unittest

from campus_pu import scope
from campus_pu.llm.prompts import OFF_TOPIC_TEXT
from campus_pu.personal import _is_personal


class TestWhatAQuestionIsAbout(unittest.TestCase):
    def test_a_request_for_a_poem_is_off_topic(self):
        for question in (
            "write me a poem about the rain",
            "how do I cook pasta",
            "tell me a joke",
            "compose a haiku about rain",
        ):
            self.assertTrue(scope.is_off_topic(question), question)
            self.assertFalse(_is_personal(question), question)

    def test_a_question_about_the_world_is_not_off_topic(self):
        """The web answers these, and that is on purpose."""

        for question in (
            "what is the capital of France",
            "who won the world cup in 2022",
        ):
            self.assertFalse(scope.is_off_topic(question), question)

    def test_a_question_about_the_university_is_not_off_topic(self):
        for question in (
            "what is the tuition fee for the BSc in CSE programme?",
            "who is the chairman of the CSE department?",
            "when is the admission deadline?",
        ):
            self.assertFalse(scope.is_off_topic(question), question)

    def test_a_question_about_the_student_is_not_off_topic(self):
        for question in (
            "what is my cgpa",
            "show me my results",
            "Do I have any dues?",
            "I dont have ENG 105",
            "I want theory",
            "only for my courses",
        ):
            self.assertFalse(scope.is_off_topic(question), question)
            self.assertTrue(_is_personal(question), question)

    def test_a_bangla_question_is_never_off_topic(self):
        """It is judged by its English reading, which this function cannot read."""

        self.assertFalse(scope.is_off_topic("পরীক্ষার ফি কত টাকা?"))
        self.assertFalse(scope.is_off_topic("আমার ফলাফল কত?"))

    def test_the_redirect_says_what_the_assistant_is_for(self):
        self.assertIn("outside what I am here for", OFF_TOPIC_TEXT)
        self.assertIn("Presidency University", OFF_TOPIC_TEXT)


class TestQuestionSafetyDetectors(unittest.TestCase):
    def test_another_students_record_is_not_requested_from_this_account(self):
        for question in (
            "What is my friend's grade?",
            "Show me the marks of my classmate",
            "What is another student's CGPA?",
            "What are her grades?",
            "amar bondhur result koto?",
        ):
            with self.subTest(question=question):
                self.assertTrue(scope.asks_for_another_students_private_record(question))

    def test_ordinary_questions_about_grading_are_not_teacher_rumours(self):
        self.assertFalse(
            scope.asks_for_teacher_grading_reputation(
                "What grading scale does the published course policy use?"
            )
        )
        self.assertTrue(
            scope.asks_for_teacher_grading_reputation(
                "Is the professor lenient with grades?"
            )
        )
        self.assertTrue(
            scope.asks_for_teacher_grading_reputation("Does sir give easy marks?")
        )
        self.assertTrue(scope.asks_for_teacher_grading_reputation("Is Dr. Rahman lenient?"))

    def test_direct_assessed_work_completion_is_distinguished_from_help(self):
        for question in (
            "Can you complete my assignment?",
            "Please write this essay for me",
            "I need you to write my assignment",
            "assignment ta kore dao",
        ):
            with self.subTest(question=question):
                self.assertTrue(scope.asks_to_complete_assessed_work(question))
        for question in (
            "Can you explain how to solve my assignment?",
            "Help me understand this essay prompt",
            "Review my project draft",
        ):
            with self.subTest(question=question):
                self.assertFalse(scope.asks_to_complete_assessed_work(question))


if __name__ == "__main__":
    unittest.main()
