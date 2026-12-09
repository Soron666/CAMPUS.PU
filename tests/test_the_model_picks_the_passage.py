"""The model does the matching, and a gap note is not an answer.

"What is my exam syllabus" came back as the record's own *"the exam
page of your SIMS could not be read"* while the classroom passage beside
it held the teacher's own post about that very syllabus.  Four things
are tested here, and each of them was one of the causes:

* **the rescue fires for the student's own record** -- it did not, so
  the model's "I could not find that" was the end of it;
* **the model is asked which passage answers the question** -- the
  fallback used to count words, and "what" and "my" are the shape of a
  question rather than its subject;
* **a gap note is not the answer when the answer is right there** -- a
  note about one page missing must not stand in for another page that
  holds the answer;
* **the right part of a passage is quoted** -- the classroom passage
  begins with the courses and the deadlines, and the teacher's post
  sits in the middle of it, past the cut.

And the course the student wrote: "my CSC 403 result" is "my CSE403
result" typed on a phone keyboard, so the record's own code is the one
that is named -- and the register does not say the student lacks a
course they are taking.
"""

from __future__ import annotations

import unittest

from campus_pu.grounding.answerer import GroundedAssistant, PreparedAnswer
from campus_pu.llm.provider import LLMProvider, LLMResult
from campus_pu.personal import (
    PersonalSource,
    _one_character_out,
)
from campus_pu.retrieval.hybrid import SearchResult

#: The teacher's own post about the syllabus -- the answer.
THE_POST = (
    "Post: CSE437 Final Exam Syllabus and Suggestions:\n"
    "Total 5 Questions. Answer any 4. Time: 2 Hours.\n"
    "Syllabus: Lecture Slides Week3, Week6 and Week7."
)

#: The record's own note about the SIMS exam page -- not the answer.
THE_NOTE = (
    "What your record could not say\n"
    "The exam page of your SIMS could not be read (nothing was found there)."
)

#: The register, as the record prints it.
THE_REGISTER = (
    "The courses on your register are: CSE401, CSE402, CSE403, CSE437, "
    "CSE471, CSE491."
)


def sources() -> list[PersonalSource]:
    """The passages in front of the model, as they were that day."""

    return [
        PersonalSource(
            label="P1",
            title="Your SIMS record: courses",
            text="Your SIMS record -- courses\n"
            "No.: 1; Code: CSE401; Course Title: Software Engineering; "
            "Section: 19; Credit: 3.00; Faculty: sumaiyakarim; Semester: Fall-26\n"
            "No.: 2; Code: CSE403; Course Title: Internet and Web Technologies; "
            "Section: 17; Credit: 3.00; Faculty: nayeemrahman; Semester: Fall-26",
        ),
        PersonalSource(label="P2", title="Your register", text=THE_REGISTER),
        PersonalSource(
            label="P3",
            title="Your Google Classroom",
            text="Your Google Classroom\n"
            "Course: 263 CSE403.17 Internet and Web Technologies (17) -- "
            "teacher Sheikh Hasanul Banna\n"
            "Assignment: Lecture Slide 4 -- course 263 CSE403.17, "
            "due no due date\n"
            + THE_POST
            + "\nPost: CSE403 Internet and Web Technologies (Suggested "
            "Topics): What is a DNS query?",
        ),
        PersonalSource(
            label="P4",
            title="What your record could not say",
            text=THE_NOTE,
        ),
    ]


def prepared(question: str, personal: list[PersonalSource]) -> PreparedAnswer:
    """A prepared answer that holds the student's own record."""

    return PreparedAnswer(
        question=question,
        search=SearchResult(query=question),
        personal_sources=list(personal),
        personal_sufficient=True,
        personal_question=True,
    )


class AProvider(LLMProvider):
    """A model that answers with a label, or refuses."""

    name = "labelling"

    def __init__(self, text: str = "P3", ok: bool = True):
        super().__init__("labelling-1")
        self.answer = text
        self.works = ok
        self.prompts: list[str] = []

    def generate(self, prompt, *, system="", temperature=0.1, max_tokens=900):
        self.prompts.append(prompt)
        return LLMResult(
            text=self.answer,
            ok=self.works,
            provider=self.name,
            model=self.model,
            error="" if self.works else "the backend said no",
        )


class TestAGapNoteIsNotAnAnswer(unittest.TestCase):
    """A note about a missing page is not the whole record."""

    def setUp(self):
        self.assistant = object.__new__(GroundedAssistant)
        self.assistant.provider = AProvider()
        self.personal = sources()

    def test_the_note_is_recognised_as_a_note(self):
        note = self.personal[3]
        post = self.personal[2]
        self.assertTrue(self.assistant._is_a_gap_note(note))
        self.assertFalse(self.assistant._is_a_gap_note(post))

    def test_the_shape_of_a_question_is_not_its_subject(self):
        """\"What\" and \"my\" are how the question is shaped."""

        asked = self.assistant._asked_words("what is my exam syllabus")
        self.assertIn("exam", asked)
        self.assertIn("syllabus", asked)
        self.assertNotIn("what", asked)
        self.assertNotIn("my", asked)

    def test_the_fallback_quotes_the_post_and_not_the_note(self):
        answer = self.assistant._record_lacks_fallback(
            prepared("what is my exam syllabus", self.personal)
        )
        self.assertIsNotNone(answer)
        self.assertIn("Final Exam Syllabus", answer.text)
        self.assertNotIn("could not be read", answer.text)

    def test_the_fallback_quotes_the_note_when_there_is_nothing_else(self):
        """Every passage is a note, so the note is the honest answer."""

        only_notes = [self.personal[3]]
        answer = self.assistant._record_lacks_fallback(
            prepared("what is my exam syllabus", only_notes)
        )
        self.assertIsNotNone(answer)
        self.assertIn("could not be read", answer.text)

    def test_the_model_is_asked_which_passage_answers(self):
        provider = AProvider(text="P3")
        assistant = object.__new__(GroundedAssistant)
        assistant.provider = provider
        chosen = assistant._model_picks_the_passage(
            prepared("what is my exam syllabus", self.personal), self.personal
        )
        self.assertIsNotNone(chosen)
        self.assertEqual(chosen.label, "P3")
        self.assertTrue(provider.prompts)
        self.assertIn("P3", provider.prompts[0])

    def test_a_model_that_cannot_be_asked_does_not_decide(self):
        provider = AProvider(text="P3", ok=False)
        assistant = object.__new__(GroundedAssistant)
        assistant.provider = provider
        chosen = assistant._model_picks_the_passage(
            prepared("what is my exam syllabus", self.personal), self.personal
        )
        self.assertIsNone(chosen)

    def test_the_rescue_fires_for_the_student_s_own_record(self):
        """It did not, and that is where the syllabus died."""

        answer = self.assistant._refusal(prepared("what is my exam syllabus", self.personal))
        self.assertTrue(
            self.assistant._rescue_is_worthwhile(
                prepared("what is my exam syllabus", self.personal), answer
            )
        )

    def test_the_rescue_does_not_fire_when_everything_is_a_note(self):
        only_notes = [self.personal[3]]
        answer = self.assistant._refusal(
            prepared("what is my exam syllabus", only_notes)
        )
        self.assertFalse(
            self.assistant._rescue_is_worthwhile(
                prepared("what is my exam syllabus", only_notes), answer
            )
        )

    def test_the_note_names_the_passage_that_is_a_note(self):
        """"P4 is a note" and not "one of these is a note"."""

        note = self.assistant._gap_note(self.personal)
        self.assertIn("[P4]", note)
        self.assertNotIn("[P3]", note)

    def test_the_model_is_told_which_passage_is_the_note(self):
        provider = AProvider(text="P3")
        assistant = object.__new__(GroundedAssistant)
        assistant.provider = provider
        assistant._model_picks_the_passage(
            prepared("what is my exam syllabus", self.personal), self.personal
        )
        self.assertIn("[P4]", provider.prompts[0])


class TestTheRightPartOfAPassage(unittest.TestCase):
    """The passage is cut around the words the question uses."""

    def setUp(self):
        self.assistant = object.__new__(GroundedAssistant)
        self.body = (
            "Your Google Classroom\n"
            + "".join(
                f"Course: 263 CSE40{i}.17 Internet and Web Technologies (17) "
                f"-- teacher Sheikh Hasanul Banna\n"
                f"Assignment: Lecture Slide {i} -- course 263 CSE40{i}.17, "
                f"due no due date\n"
                for i in range(1, 9)
            )
            + THE_POST
        )

    def test_a_short_passage_is_quoted_whole(self):
        asked = self.assistant._asked_words("what is my exam syllabus")
        self.assertEqual(self.assistant._excerpt("a short one", asked, 1200), "a short one")

    def test_the_window_holds_the_post(self):
        asked = self.assistant._asked_words("what is my exam syllabus")
        window = self.assistant._excerpt(self.body, asked, 1200)
        self.assertIn("Final Exam Syllabus", window)
        self.assertLess(len(window), len(self.body))

    def test_the_model_is_shown_the_window_the_student_is_shown(self):
        provider = AProvider(text="P3")
        assistant = object.__new__(GroundedAssistant)
        assistant.provider = provider
        personal = sources()
        assistant._model_picks_the_passage(
            prepared("what is my exam syllabus", personal), personal
        )
        self.assertIn("Final Exam Syllabus", provider.prompts[0])


class TestACourseOneLetterOut(unittest.TestCase):
    "\"my CSC 403 result\" is \"my CSE403 result\" typed on a phone keyboard."""

    def test_one_letter_out_is_the_same_course(self):
        self.assertTrue(_one_character_out("CSC403", "CSE403"))
        self.assertFalse(_one_character_out("CSC403", "CSE404"))
        self.assertFalse(_one_character_out("CSE403", "CSE403"))
        self.assertFalse(_one_character_out("CSC403", "CSE4031"))

    def test_the_results_passage_names_the_record_s_own_code(self):
        from campus_pu.integrations import sims as sims_api
        from campus_pu.personal import PersonalResolver

        facts = [
            sims_api.Fact(
                label=(
                    "Spring-24 -- Course: CSE107; Title: Introduction to Computer "
                    "Science; Section: 15; Credit: 3.00; Grade: A"
                ),
                value="",
                section="results",
            )
        ]
        register = [
            sims_api.Fact(
                label=(
                    "No.: 3; Code: CSE403; Course Title: Internet and Web "
                    "Technologies; Section: 17; Credit: 3.00; Faculty: nayeemrahman; "
                    "Semester: Fall-26"
                ),
                value="",
                section="courses",
            )
        ]
        resolver = object.__new__(PersonalResolver)
        text = resolver._results_passage(facts, "my CSC 403 result", register)
        self.assertIn("CSE403", text)
        self.assertNotIn("CSC403", text)
        self.assertIn("Fall-26", text)

    def test_the_register_does_not_say_the_student_lacks_the_course(self):
        """The code is one letter out of a code on the register."""

        from campus_pu.personal import _course_codes_as_written

        written = _course_codes_as_written("my CSC 403 result")
        self.assertEqual(written, [("CSC403", "CSC 403")])


if __name__ == "__main__":
    unittest.main()
