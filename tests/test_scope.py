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


if __name__ == "__main__":
    unittest.main()
