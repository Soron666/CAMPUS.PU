"""The record says what is true about the student's own work.

The student showed Google Classroom saying "Turned in late" for an
assignment, and CAMPUS.PU answered that it "was not turned in".  Three
things were wrong, one after another:

* **The reader never read the state.**  The Classwork list writes the
  state on a chip beside the work -- "Completed Assignment" for work the
  student has handed in -- and the reader knew no such word, so the
  state came out empty.
* **An empty state was read as "not turned in".**  A record that says
  nothing about what the student did is not a record that says they did
  nothing, and the commands said it anyway.
* **The model filled the gap.**  The passage the model read left the
  state out, and the model wrote what it thought was true.  So the
  passage now says the state, and says when the classroom says nothing
  about it.

The rules the files hold now:

* the chip is read first, and "not turned in" is found before "turned in"
  -- the longer phrase holds the shorter one inside it;
* "completed" and "late" are work the student has done;
* a state that is not there stays unknown, and every place that shows
  the state says which of the two it is looking at;
* a warning about "another section" does not land on the student's own
  section.

Run:
    python run_tests.py
"""

from __future__ import annotations

import unittest
from pathlib import Path

from campus_pu import commands
from campus_pu.commands import Records
from campus_pu.integrations import google_pages

ROOT = Path(__file__).resolve().parents[1]


def _course(name="263 CSE403.17 Internet and Web Technologies", assignments=None):
    return {
        "id": "c1",
        "name": name,
        "section": "17",
        "teacher": "nayeemrahman",
        "assignments": list(assignments or []),
        "error": "",
    }


def _work(title="Assignment 1", due="2026-10-23", state="", submission=""):
    return {
        "title": title,
        "due": due,
        "state": state,
        "submission_state": submission,
        "link": "",
        "description": "",
        "type": "1",
    }


class TestTheReaderKnowsTheWords(unittest.TestCase):
    """The chip beside the work is where Classroom says the state."""

    def test_a_completed_assignment_is_read_as_completed(self):
        """The Classwork list writes "Completed Assignment"."""

        state = google_pages._work_state(
            "Completed Assignment",
            "Completed Assignment assignment Assignment 1 Due Oct 23, 3:00 PM",
            [],
        )
        self.assertEqual(state, "completed")

    def test_not_turned_in_is_not_read_as_turned_in(self):
        """The longer phrase holds the shorter one inside it."""

        state = google_pages._work_state("Not turned in", "", [])
        self.assertEqual(state, "not turned in")

    def test_turned_in_late_is_kept_as_it_is(self):
        state = google_pages._work_state("Turned in late", "", [])
        self.assertEqual(state, "turned in late")

    def test_a_work_with_no_state_still_has_no_state(self):
        """The chip of a work the student has not handed in says the kind."""

        state = google_pages._work_state(
            "Assignment",
            "Assignment 1 Due Oct 23, 3:00 PM more_vert More options",
            [],
        )
        self.assertEqual(state, "")

    def test_a_title_that_holds_a_word_is_not_that_word(self):
        """"Template" holds "late" inside it, and a title is not a state."""

        state = google_pages._work_state(
            "",
            "Assignment Template Due Nov 3",
            [],
        )
        self.assertEqual(state, "")


class TestWhatCountsAsHandedIn(unittest.TestCase):
    def test_completed_work_is_handed_in(self):
        self.assertTrue(commands.is_turned_in({"state": "completed"}))

    def test_work_handed_in_late_is_handed_in(self):
        """Google writes the state LATE for work that went in late."""

        self.assertTrue(commands.is_turned_in({"submission_state": "LATE"}))

    def test_work_turned_in_is_handed_in(self):
        self.assertTrue(commands.is_turned_in({"submission_state": "TURNED_IN"}))

    def test_work_not_turned_in_is_not_handed_in(self):
        self.assertFalse(commands.is_turned_in({"submission_state": "NOT_TURNED_IN"}))

    def test_a_state_that_is_not_there_is_unknown(self):
        """An empty state is not a saying that the student did nothing."""

        self.assertTrue(commands.state_is_unknown({"state": "", "submission_state": ""}))
        self.assertFalse(commands.state_is_unknown({"state": "completed"}))
        published = {"state": "PUBLISHED", "submission_state": ""}
        self.assertTrue(commands.state_is_unknown(published))
        self.assertIn("could not be verified", commands.state_in_words(published))

    def test_the_words_of_an_unknown_state_say_it_cannot_be_verified(self):
        wording = commands.state_in_words({"state": "", "submission_state": ""})
        self.assertIn("could not be verified", wording)
        self.assertNotIn("not turned in", wording)

    def test_the_words_of_a_known_state_are_used(self):
        self.assertEqual(
            commands.state_in_words({"submission_state": "TURNED_IN"}), "turned in"
        )
        self.assertEqual(
            commands.state_in_words({"submission_state": "NOT_TURNED_IN"}), "not turned in"
        )


class TestTheCommandsSpeakTheTruth(unittest.TestCase):
    def test_the_assignments_command_does_not_accuse(self):
        records = Records(courses=[_course(assignments=[_work("Lab", due="2026-10-23")])])
        result = commands.BY_NAME["assignments"].run(records)
        self.assertNotIn("not turned in", result.text)
        self.assertIn("could not be verified", result.text)

    def test_work_with_an_unknown_state_is_not_called_missed(self):
        """A quiet record is not a saying that the student did nothing."""

        records = Records(courses=[_course(assignments=[_work("Lab", due="2026-10-23")])])
        result = commands.BY_NAME["missing"].run(records)
        self.assertNotIn("Past its due date and not turned in", result.text)

    def test_work_the_classroom_calls_missing_is_still_missed(self):
        records = Records(
            courses=[
                _course(assignments=[_work("Lab", due="2026-10-23", submission="not turned in")])
            ]
        )
        result = commands.BY_NAME["missing"].run(records)
        self.assertIn("Past its due date and not turned in", result.text)

    def test_completed_work_is_listed_as_handed_in(self):
        records = Records(
            courses=[
                _course(
                    assignments=[
                        _work("Essay", due="2026-10-23", submission="completed")
                    ]
                )
            ]
        )
        result = commands.BY_NAME["submitted"].run(records)
        self.assertIn("Essay", result.text)

    def test_the_student_can_ask_for_the_completed_assignments(self):
        """The student's own words have to reach the command."""

        self.assertEqual(commands.match("my completed assignments").name, "submitted")
        self.assertEqual(commands.match("what have i completed").name, "submitted")


class TestTheWarningKnowsWhoseRowItIs(unittest.TestCase):
    """A warning about another section does not land on their own section."""

    class _Course:
        def __init__(self, code: str, section: str):
            self.code = code
            self.section = section

    def _assistant(self):
        from campus_pu.grounding.answerer import GroundedAssistant

        return GroundedAssistant.__new__(GroundedAssistant)

    def test_a_row_that_names_their_own_section_is_their_own(self):
        assistant = self._assistant()
        register = [self._Course("CSE401", "19")]
        blocks = ["**.** in *CSE401-19 (Software Engineering)*: @all CSE401/19"]
        self.assertTrue(assistant._names_their_own_section(blocks, register))

    def test_a_row_of_another_section_is_not_their_own(self):
        assistant = self._assistant()
        register = [self._Course("CSE401", "19")]
        blocks = ["EEE311, section 16, 2:15 PM - 3:45 PM, Room 404"]
        self.assertFalse(assistant._names_their_own_section(blocks, register))

    def test_a_message_has_no_time_and_no_room(self):
        """The warning is about the time and the room, so it needs them."""

        assistant = self._assistant()
        blocks = ["@all CSE401/19 Final Exam Suggestion"]
        self.assertFalse(assistant._holds_a_time_and_a_room(blocks))

    def test_a_schedule_row_has_a_time_and_a_room(self):
        assistant = self._assistant()
        blocks = ["CSE401, section 19, 4 January 27 Monday, 8:00 AM - 10:00 AM, Room 217"]
        self.assertTrue(assistant._holds_a_time_and_a_room(blocks))


if __name__ == "__main__":
    unittest.main()
