"""The questions a student actually asked, and the answers they got.

Eight questions were asked in one sitting and eight of them came back
wrong.  They are written down here, because a fix that is not tested
against the question that caused it is a fix that will not happen again.

What was wrong, and why
-----------------------

1. *"I dont have ENG 105"* -- the question names a course and nothing
   else.  No topic word ("course", "register", "taking") is in it, so
   the register was never read, and the student was told their own
   record held nothing.  **A course code is a subject**: the register
   is what answers it.

2. *"theory"* on its own, and *"I want theory"* -- the word names the
   written schedule, but only when the question also says "exam" or
   "schedule".  On its own it named no kind, so both schedules were
   offered and the laboratory one won.

3. *"only for my courses"* -- a follow-up that names no kind at all.
   The kind has to come from the conversation.

4. *"only 18"* -- two words, and the open web was asked for it.  The
   answer that came back was a directory of adult sites.

5. *"give me theory exam routine"* -- the whole table was quoted, the
   other students' rows included, and the student's own rows were not
   marked out.  The passage says which rows are theirs; the prompt has
   to tell the model to answer with those.

6. *"What is the tuition fee for the BSc in CSE programme?" -- two
   totals, 7,47,800 and 7,29,800, with no way to tell which one the
   university charges.
"""

from __future__ import annotations

import unittest

from campus_pu import figures
from campus_pu.integrations.websearch import question_is_external
from campus_pu.kinds import FINAL, LAB, loose_kind, question_kind
from campus_pu.grounding.answerer import _day_notes
from campus_pu.llm.prompts import build_grounded_prompt
from campus_pu.personal import _course_codes_in, _is_personal, detect_topics


class TestACourseCodeIsASubject(unittest.TestCase):
    def test_the_code_is_found_with_and_without_a_space(self):
        """A student typing on a phone separates the letters and the digits."""

        self.assertEqual(_course_codes_in("I dont have ENG 105"), {"ENG105"})
        self.assertEqual(_course_codes_in("what about cse401?"), {"CSE401"})
        self.assertEqual(_course_codes_in("ENG 105 and CSE 401"), {"ENG105", "CSE401"})

    def test_an_ordinary_number_is_not_a_course(self):
        """"the 105 deadline" is not a course called THE105."""

        self.assertEqual(_course_codes_in("the 105 deadline"), set())
        self.assertEqual(_course_codes_in("in 2026 we will"), set())

    def test_the_code_fetches_the_register(self):
        """The register is what answers "do I have this course?"."""

        self.assertIn("courses", detect_topics("I dont have ENG 105"))
        self.assertIn("courses", detect_topics("what grade did I get in cse322"))

    def test_a_question_without_a_code_reads_no_register(self):
        """The rule is narrow on purpose."""

        self.assertNotIn("courses", detect_topics("what are the admission requirements?"))


class TestTheWordAloneNamesTheKind(unittest.TestCase):
    def test_the_word_alone_names_the_schedule(self):
        self.assertEqual(loose_kind("theory"), FINAL)
        self.assertEqual(loose_kind("lab"), LAB)
        self.assertEqual(loose_kind("I want theory"), FINAL)
        self.assertEqual(loose_kind("give me theory"), FINAL)

    def test_the_word_with_something_else_names_no_kind(self):
        """A course called "Theory of Computation" is not a kind of exam."""

        self.assertIsNone(loose_kind("theory of computation"))
        self.assertIsNone(loose_kind("what is theory of computation"))
        self.assertIsNone(loose_kind("the final fee"))
        self.assertIsNone(loose_kind("only for my courses"))

    def test_the_kind_is_inherited_from_the_turn_before(self):
        """A follow-up that names no kind is still about that kind."""

        from campus_pu.grounding.answerer import _kind_from_history

        class Turn:
            def __init__(self, question):
                self.question = question

        class History:
            def __init__(self, turns):
                self.turns = turns

        history = History([Turn("give me theory exam routine"), Turn("theory")])
        self.assertEqual(_kind_from_history(history), FINAL)

    def test_the_strict_rule_still_holds(self):
        """The exam word is still needed for the strict reading."""

        self.assertIsNone(question_kind("theory"))
        self.assertEqual(question_kind("my theory exam schedule"), FINAL)


class TestThePromptPrefersTheStudentsOwnRows(unittest.TestCase):
    def _prompt(self) -> str:
        return build_grounded_prompt(
            "give me theory exam routine",
            [
                (
                    "P1",
                    "The student's SIMS register lists: CSE401, CSE402.\n"
                    "THIS ROW IS THE STUDENT'S -- CSE401, section 19: 18 January 27.\n"
                    'IMPORTANT -- in "LAB Exam routine" these courses are NOT on '
                    "the student's register, so those rows are not the student's "
                    "exam: CHE101 section 17.",
                )
            ],
        )

    def test_the_prompt_says_to_answer_with_the_students_own_rows(self):
        prompt = self._prompt()
        self.assertIn("marks a row as the student's own", prompt)
        self.assertIn("belongs to another student", prompt)

    def test_the_personal_note_is_not_repeated(self):
        """The note was in the prompt twice; the second copy said nothing new."""

        prompt = self._prompt()
        self.assertEqual(prompt.count("these are the student's own records"), 1)


class TestTheOneFigureTheUniversityPublishes(unittest.TestCase):
    def test_the_note_is_written_when_both_figures_are_in_front_of_the_model(self):
        notes = figures.notes_for(
            [
                "Programs: BSc in CSE Day Batch; Total Fee (BDT): 7,29,800/-",
                "Programs: BSc in CSE Day Batch; Total Fee (BDT): 7,47,800/-",
                "Programs: BSc in CSE Day Batch; Total Fee (BDT): 747,800/-",
            ]
        )
        self.assertIn(0, notes)
        self.assertNotIn(1, notes)
        self.assertNotIn(2, notes)
        self.assertIn("7,47,800", notes[0])

    def test_the_same_figure_written_two_ways_is_one_figure(self):
        """The admissions pages write it without the separators."""

        notes = figures.notes_for(
            [
                "Total Fee (BDT): 7,29,800/-",
                "Total Fee (BDT): 747,800/-",
            ]
        )
        self.assertIn(0, notes)

    def test_one_figure_alone_is_not_a_conflict(self):
        """Nothing to resolve when only one version is in the answer."""

        self.assertEqual(figures.notes_for(["Total Fee (BDT): 7,29,800/-"]), {})
        self.assertEqual(figures.notes_for(["Total Fee (BDT): 7,47,800/-"]), {})


class TestAFragmentIsNotAWebQuestion(unittest.TestCase):
    def test_the_fragment_is_judged_by_the_students_own_words(self):
        """"only 18" was widened to "only 18 theory" and searched anyway."""

        self.assertFalse(question_is_external("only 18", reading="only 18 theory"))
        self.assertFalse(question_is_external("theory"))
        self.assertFalse(question_is_external("theory", reading="theory"))

    def test_a_short_real_question_is_still_external(self):
        """The weather has a service of its own, and it is two words."""

        self.assertTrue(question_is_external("Dhaka weather"))

    def test_a_short_question_about_the_world_is_not_external(self):
        """Two words about the world are not asked of the web either.

        The web fills a gap in what this university published; it is not
        a general search engine behind a university corpus.
        """

        self.assertFalse(question_is_external("top universities ranking"))


class TestTheScheduleIsTheStudentsOwn(unittest.TestCase):
    def test_a_request_for_a_routine_is_a_personal_question(self):
        """The routine in the corpus is the student's own programme's."""

        self.assertTrue(_is_personal("give me theory exam routine"))
        self.assertFalse(_is_personal("tell me about the exam fee"))

    def test_the_word_that_names_a_kind_reads_the_register(self):
        """"theory" is a question about the student's own examination."""

        self.assertIn("exam", detect_topics("theory"))
        self.assertIn("exam", detect_topics("I want theory"))
        self.assertTrue(_is_personal("theory"))

    def test_a_bare_day_points_at_the_rows_of_that_day(self):
        """"only 18" is about the rows dated the 18th."""

        body = (
            "CSE Weekend FINAL Schedule - Fall 2026 (theory)\n"
            "No.: 42; Date: 18 January 27 Friday; Course Code: CSE401; Sec.: 19; "
            "Time: 10:30 AM - 12:30 PM; Room: 215\n"
            "No.: 2; Date: 4 January 27 Friday; Course Code: CSE437; Sec.: 17; "
            "Time: 8:00 AM - 10:00 AM"
        )
        notes = _day_notes("only 18", [body])
        self.assertIn(0, notes)
        self.assertIn("18 January 27", notes[0])
        self.assertEqual(_day_notes("theory", [body]), {})
        self.assertEqual(_day_notes("when is my exam on 18 December", [body]), {})


if __name__ == "__main__":
    unittest.main()
