"""The passages answer it; the model says they do not.

Three failures are tested here, and they are one failure in three
shapes: the system declining a question whose answer it was holding.

* **The web was asked the wrong question.**  "What are the admission
  requirements for CSE?" was sent to the open web, which answered with
  Harvard's and Yale's requirements, and the model -- handed two
  universities' answers and this university's own -- declined, because
  they did not agree.  "The fees for msc" was sent to the web, which
  answered with the price of an MSC **cruise**.

* **A request was read as a possessive.**  "Can you please tell me
  about the scholarship?" carries a "me", so it went to the student's
  own record, and the record holds no scholarship scheme -- while the
  waiver table sat in the corpus.

* **Half an answer was thrown away.**  "What is my CGPA and my
  attendance?" has two answers, and the model gave one of them and
  declined the other.  The whole answer was scored as a refusal, and
  the CGPA was thrown away with it.
"""

from __future__ import annotations

import unittest

from campus_pu.grounding.answerer import split_partial_refusal
from campus_pu.integrations.websearch import question_is_external
from campus_pu.personal import _is_personal


class TestTheWebIsOnlyAskedAboutTheWorld(unittest.TestCase):
    """The web answers the world; the university answers the university."""

    def test_the_admission_requirements_are_not_a_world_question(self):
        # The search answered this with Harvard's and Yale's.
        self.assertFalse(
            question_is_external("What are the admission requirements for CSE?")
        )

    def test_the_fees_of_this_university_are_not_a_world_question(self):
        # The search answered this with the price of a cruise.
        self.assertFalse(question_is_external("plz tell me the fees for msc"))

    def test_the_semester_fee_of_this_university_is_not_a_world_question(self):
        self.assertFalse(
            question_is_external("What is the semester fee of BSc in CSE?")
        )

    def test_the_requirement_for_admission_is_not_a_world_question(self):
        self.assertFalse(
            question_is_external("What is the requirment for taking admission?")
        )

    def test_the_notice_on_the_university_website_is_not_a_world_question(self):
        self.assertFalse(
            question_is_external("What is the latest circular on the university website?")
        )

    def test_the_student_is_not_a_world_question(self):
        self.assertFalse(
            question_is_external("Which courses did I pass in the last semester?")
        )

    def test_the_news_about_other_universities_is_not_searched(self):
        # The news of other universities is the world's news, and this
        # assistant is for one university.
        self.assertFalse(
            question_is_external("What is the latest news about Bangladesh universities?")
        )

    def test_the_weather_is_still_answered(self):
        # The weather is a lookup of the student's own city and not a
        # search, and it comes from a service of its own.
        self.assertTrue(question_is_external("What is the weather in Dhaka today?"))

    def test_another_university_is_not_answered(self):
        # Another institution's rules are not this university's rules,
        # even though the words are the same words -- and this
        # assistant does not answer for other institutions.
        self.assertFalse(
            question_is_external(
                "What are the fees of other private universities in Bangladesh?"
            )
        )

    def test_a_question_about_the_world_is_not_answered(self):
        # The web fills a gap in what this university published.  It is
        # not a general search engine behind a university corpus.
        self.assertFalse(question_is_external("What is the capital of France?"))
        self.assertFalse(question_is_external("Who won the last world cup?"))
        self.assertFalse(question_is_external("top universities ranking"))

    def test_a_gap_in_the_university_is_still_searched(self):
        # The corpus comes first, and when it is silent about this
        # university the web is asked to fill the hole.
        self.assertTrue(
            question_is_external(
                "What are the admission requirements for CSE?",
                gap=True,
            )
        )

    def test_the_caller_can_say_the_question_is_about_the_student(self):
        # The record's own decision is better made than one made from
        # the words alone, and it is made before anything is fetched.
        self.assertFalse(question_is_external("What is it?", personal=True))


class TestARequestIsNotAPossessive(unittest.TestCase):
    """A request for information is not ownership of it."""

    def test_asking_about_the_scholarship_is_not_the_student_s_own(self):
        self.assertFalse(_is_personal("Can you please tell me about the scholarship?"))

    def test_asking_about_the_hostel_is_not_the_student_s_own(self):
        self.assertFalse(_is_personal("Tell me about the hostel."))

    def test_showing_my_own_results_is_the_student_s_own(self):
        self.assertTrue(_is_personal("show me my results"))

    def test_the_student_s_own_attendance_is_their_own(self):
        self.assertTrue(_is_personal("tell me about my attendance"))

    def test_the_programme_s_fees_are_the_university_s(self):
        self.assertFalse(_is_personal("plz tell me the fees for msc"))


class TestHalfAnAnswerIsStillAnAnswer(unittest.TestCase):
    """Two questions on one line have two answers."""

    def test_an_answered_half_is_separated_from_a_declined_half(self):
        answer, caveat = split_partial_refusal(
            "CGPA: 3.63 [P2]\n"
            "I could not find that in the Presidency University documents I "
            "have for the attendance part."
        )
        self.assertIn("3.63", answer)
        self.assertIn("[P2]", answer)
        self.assertIn("attendance", caveat)

    def test_a_plain_refusal_is_still_a_refusal(self):
        self.assertIsNone(
            split_partial_refusal(
                "I could not find that in the Presidency University documents "
                "I have. Please contact the Admissions Office."
            )
        )

    def test_a_refusal_with_boilerplate_after_it_is_still_a_refusal(self):
        self.assertIsNone(
            split_partial_refusal(
                "I could not find a reliable answer to that -- not in the "
                "Presidency University documents I have, and not in the web "
                "results I searched for it.\n\n"
                "Where the information exists, this assistant will use it and "
                "say where it came from; it will not guess."
            )
        )

    def test_an_answer_that_is_not_a_refusal_is_not_split(self):
        self.assertIsNone(
            split_partial_refusal(
                "The admission requirements are: an application form, two "
                "photographs and photocopies of the certificates [S4]."
            )
        )


if __name__ == "__main__":
    unittest.main()
