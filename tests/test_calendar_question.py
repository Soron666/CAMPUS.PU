"""A question about *your* calendar is not a question about the calendar.

The university publishes an academic calendar, and the student has a
calendar of their own.  "What is on my calendar?" was answered with
the academic calendar's "0 scheduled activities" while the student's
own calendar could not be read -- a confident answer about the wrong
calendar, and it did not say that anything was missing.

Two rules are kept here:

  * "calendar" is a topic only the student's own record can answer,
    so a personal calendar question is never answered from the
    university's documents;
  * the refusal carries the note, so the answer says which page could
    not be read and what to do about it wherever it is read -- in a
    terminal, on a phone, in a message on WhatsApp -- and not only in
    a box on the page.
"""

from __future__ import annotations

import unittest

from campus_pu.grounding.answerer import GroundedAssistant
from campus_pu.personal import RECORD_TOPICS


class TestTheCalendarIsTheStudentsOwn(unittest.TestCase):
    """The narrowing is on the topic, and the topic is right."""

    def test_calendar_is_a_record_topic(self):
        self.assertIn("calendar", RECORD_TOPICS)

    def test_a_personal_calendar_question_needs_the_record(self):
        from campus_pu.personal import _is_personal, detect_topics

        question = "what is on my calendar?"
        self.assertTrue(_is_personal(question))
        self.assertTrue(bool(set(detect_topics(question)) & RECORD_TOPICS))

    def test_the_university_calendar_is_still_a_public_question(self):
        from campus_pu.personal import _is_personal, detect_topics

        question = "what is the academic calendar?"
        # The topic is there and the record could answer it, but the
        # question is not about the student -- and the record question
        # needs both, so the corpus answers this one.
        self.assertIn("calendar", detect_topics(question))
        self.assertFalse(_is_personal(question))

    def test_the_topic_alone_does_not_make_it_personal(self):
        from campus_pu.personal import _is_personal

        self.assertFalse(_is_personal("what is the academic calendar?"))


class TestTheRefusalCarriesTheNote(unittest.TestCase):
    """The note says which page and why, and what to do about it."""

    def _prepared(self, notes):
        class Prepared:
            signed_out = False
            off_topic = False
            personal_question = True
            personal_notes = notes

        return Prepared()

    def test_the_note_is_in_the_answer(self):
        assistant = object.__new__(GroundedAssistant)
        prepared = self._prepared(
            ["Google Calendar could not be read. Press 'Sign in again' on the Google card."]
        )
        text = assistant._refusal_text(prepared)
        self.assertIn("your own record", text)
        self.assertIn("Press 'Sign in again'", text)

    def test_a_refusal_without_a_note_is_unchanged(self):
        from campus_pu.llm.prompts import PERSONAL_REFUSAL_TEXT

        assistant = object.__new__(GroundedAssistant)
        self.assertEqual(assistant._refusal_text(self._prepared([])), PERSONAL_REFUSAL_TEXT)

    def test_a_refusal_with_no_notes_at_all_is_unchanged(self):
        from campus_pu.llm.prompts import PERSONAL_REFUSAL_TEXT

        class Prepared:
            signed_out = False
            off_topic = False
            personal_question = True

        assistant = object.__new__(GroundedAssistant)
        self.assertEqual(assistant._refusal_text(Prepared()), PERSONAL_REFUSAL_TEXT)

    def test_a_page_that_would_not_open_gets_the_right_sentence(self):
        from campus_pu.llm.prompts import RECORD_UNREADABLE_TEXT

        assistant = object.__new__(GroundedAssistant)
        prepared = self._prepared(
            ["Google Calendar could not be read. Press 'Sign in again' on the Google card."]
        )
        text = assistant._refusal_text(prepared)
        # The record was found; the page would not open.  "I could not
        # find that in your own record" would be false.
        self.assertTrue(text.startswith(RECORD_UNREADABLE_TEXT))
        self.assertNotIn("I could not find that in your own record", text)
        self.assertIn("Press 'Sign in again'", text)


class TestTheNoteGoesIntoTheAnswer(unittest.TestCase):
    """A model that leaves out the instruction must not lose it.

    The model writes the answer, and a model told to explain a page
    that would not open says what went wrong and leaves out the one
    thing the student can do about it.  The note is the record's own
    words and it has the instruction in it.
    """

    def _prepared(self, notes):
        class Prepared:
            signed_out = False
            off_topic = False
            personal_question = True
            personal_notes = notes

        return Prepared()

    def test_an_answer_without_the_instruction_gets_the_note(self):
        assistant = object.__new__(GroundedAssistant)
        prepared = self._prepared(
            ["Google Calendar could not be read. Press 'Sign in again' on the Google card."]
        )
        text = assistant._carry_the_note(
            "Your Google Calendar could not be read because Google is asking for your password.",
            prepared,
        )
        self.assertIn("Press 'Sign in again'", text)
        self.assertIn("Your Google Calendar could not be read", text)

    def test_an_answer_with_the_instruction_is_left_alone(self):
        assistant = object.__new__(GroundedAssistant)
        prepared = self._prepared(
            ["Google Calendar could not be read. Press 'Sign in again' on the Google card."]
        )
        answer = "Your Google Calendar could not be read. Press 'Sign in again' on the Google card."
        self.assertEqual(assistant._carry_the_note(answer, prepared), answer)

    def test_an_answer_without_a_note_is_left_alone(self):
        assistant = object.__new__(GroundedAssistant)
        prepared = self._prepared([])
        answer = "Your attendance is 87 percent."
        self.assertEqual(assistant._carry_the_note(answer, prepared), answer)


if __name__ == "__main__":
    unittest.main()
