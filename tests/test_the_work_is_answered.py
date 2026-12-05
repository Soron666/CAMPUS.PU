"""A question about the student's own work is answered as an answer.

The student asked "What do I need to include in the Assignment on Pathao's
Web Technologies for 263 CSE403.17 Internet and Web Technologies?" and got
a wall of quoted passages: the SIMS courses, the timetable, the profile,
the register and the classroom -- and no answer.

Three faults, one question.

* **The passages were off topic.**  The course code in the question made
  the assistant read the register as well, so the courses, the timetable
  and the profile were handed to the model beside the classroom: six
  passages, and the model answered none of them.

* **The question was read as two questions.**  "Internet **and** Web
  Technologies" is a course title, and the "and" made the question two
  parts -- so when the model did not answer, every passage of the record
  was quoted one after another.

* **The model was told the record cannot answer it.**  The coursework is
  not the record: it holds what the teacher **wrote**.  A model told to
  answer from the record read the coursework as more of the same and
  declined, while the teacher's own post -- in front of it -- listed the
  very topics the assignment was about.

These are the rules that fix them.
"""

from __future__ import annotations

import unittest

from campus_pu.grounding.answerer import GroundedAssistant, PreparedAnswer
from campus_pu.llm.prompts import SYSTEM_PROMPT, SYSTEM_PROMPT_COURSEWORK
from campus_pu.llm.prompts import system_prompt_in
from campus_pu.personal import PersonalSource, detect_topics, question_has_parts
from campus_pu.retrieval.hybrid import SearchResult

THE_QUESTION = (
    "What do I need to include in the Assignment on Pathao's Web "
    "Technologies for 263 CSE403.17 Internet and Web Technologies?"
)


def prepared(question: str, personal: list[PersonalSource]) -> PreparedAnswer:
    """A prepared answer that holds the student's own record."""

    return PreparedAnswer(
        question=question,
        search=SearchResult(query=question),
        personal_sources=list(personal),
        personal_sufficient=True,
        personal_question=True,
    )


class TestThePassagesAreOnTopic(unittest.TestCase):
    """A question about the work reads the classroom and nothing else."""

    def test_a_question_about_the_work_does_not_read_the_register(self):
        # The course code in the question used to add the register, and
        # with it the courses, the timetable and the profile.
        topics = detect_topics(THE_QUESTION)
        self.assertIn("coursework", topics)
        self.assertNotIn("courses", topics)

    def test_a_course_code_alone_still_reads_the_register(self):
        # The rule is not "a course code is never about the register".
        self.assertIn("courses", detect_topics("do I have CSE403?"))

    def test_a_question_about_a_result_still_reads_the_record(self):
        topics = detect_topics("what is my CGPA in CSE403?")
        self.assertIn("results", topics)


class TestTheQuestionIsOneQuestion(unittest.TestCase):
    """"Internet and Web Technologies" is a course title."""

    def test_a_course_title_is_not_two_questions(self):
        self.assertFalse(question_has_parts(THE_QUESTION))

    def test_two_subjects_are_two_questions(self):
        self.assertTrue(question_has_parts("What are my CGPA and my attendance?"))

    def test_the_same_subject_twice_is_one_question(self):
        self.assertFalse(question_has_parts("What are my grades and my grade?"))


class TestTheCourseworkPrompt(unittest.TestCase):
    """The coursework is not the record, and the model is told so."""

    def test_the_coursework_prompt_names_the_coursework(self):
        self.assertIn("coursework", SYSTEM_PROMPT_COURSEWORK)
        self.assertIn(
            "what the teacher's post says about it", SYSTEM_PROMPT_COURSEWORK
        )

    def test_the_coursework_prompt_is_used_when_the_coursework_is_a_source(self):
        assistant = object.__new__(GroundedAssistant)
        answer = prepared(
            THE_QUESTION,
            [
                PersonalSource(
                    label="P1",
                    title="Your Google Classroom",
                    text="Your Google Classroom\nCourse: 263 CSE403.17",
                    origin="Google Classroom",
                )
            ],
        )
        self.assertEqual(
            assistant._system_prompt(answer), system_prompt_in("", SYSTEM_PROMPT_COURSEWORK)
        )

    def test_the_ordinary_prompt_does_not_move(self):
        # With no coursework among the sources the prompt is byte for byte
        # what it was: the measured behaviour of the corpus-only assistant
        # must not move because the coursework learned to answer.
        assistant = object.__new__(GroundedAssistant)
        answer = prepared(
            "what is my cgpa?",
            [
                PersonalSource(
                    label="P1",
                    title="Your SIMS record: profile",
                    text="Your SIMS record -- profile",
                    origin="SIMS",
                )
            ],
        )
        self.assertEqual(assistant._system_prompt(answer), SYSTEM_PROMPT)

    def test_the_coursework_prompt_keeps_the_language_rule(self):
        # A student who asked for the answer in English still gets it in
        # English: the rule is replaced, not dropped.
        self.assertIn(
            "Answer in English",
            system_prompt_in("english", SYSTEM_PROMPT_COURSEWORK),
        )


if __name__ == "__main__":
    unittest.main()
