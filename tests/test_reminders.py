"""Reminders, and the alarm that rings them."""

from __future__ import annotations

import datetime
import tempfile
import unittest
from pathlib import Path

from campus_pu.reminders import (
    ReminderStore,
    parse_when,
    reminders_path,
    speakable,
    split_when,
)


class TestParsing(unittest.TestCase):
    """A moment is read out of the student's own words, or it is not."""

    def setUp(self):
        self.now = datetime.datetime(2026, 12, 1, 10, 0, 0)

    def _at(self, text):
        return datetime.datetime.fromtimestamp(parse_when(text, self.now))

    def test_in_twenty_minutes(self):
        self.assertEqual(self._at("in 20 minutes"), datetime.datetime(2026, 12, 1, 10, 20))

    def test_in_two_hours(self):
        self.assertEqual(self._at("in 2 hours"), datetime.datetime(2026, 12, 1, 12, 0))

    def test_after_three_days(self):
        self.assertEqual(self._at("after 3 days"), datetime.datetime(2026, 12, 4, 10, 0))

    def test_at_five_in_the_afternoon(self):
        self.assertEqual(self._at("at 5 pm"), datetime.datetime(2026, 12, 1, 17, 0))

    def test_at_seven_in_the_morning(self):
        self.assertEqual(self._at("at 7am"), datetime.datetime(2026, 12, 2, 7, 0))

    def test_a_time_that_has_passed_is_the_next_one(self):
        self.assertEqual(self._at("at 9am"), datetime.datetime(2026, 12, 2, 9, 0))

    def test_tomorrow_at_nine(self):
        self.assertEqual(
            self._at("tomorrow at 9"), datetime.datetime(2026, 12, 2, 9, 0)
        )

    def test_tomorrow_morning(self):
        self.assertEqual(
            self._at("tomorrow morning"), datetime.datetime(2026, 12, 2, 8, 0)
        )

    def test_tonight(self):
        self.assertEqual(self._at("tonight"), datetime.datetime(2026, 12, 1, 21, 0))

    def test_twenty_three_thirty(self):
        self.assertEqual(self._at("at 23:30"), datetime.datetime(2026, 12, 1, 23, 30))

    def test_on_friday(self):
        # 1 Dec 2026 is a Tuesday, so Friday is the 4th.
        self.assertEqual(self._at("on friday at 10am"), datetime.datetime(2026, 12, 4, 10, 0))

    def test_a_line_with_no_time_says_so(self):
        self.assertIsNone(parse_when("submit the assignment", self.now))

    def test_an_empty_line_says_so(self):
        self.assertIsNone(parse_when("", self.now))


class TestSplitting(unittest.TestCase):
    """The thing to be reminded of, and the time it is for."""

    def test_the_time_comes_last(self):
        what, when = split_when("remind me to submit the assignment at 5pm")
        self.assertEqual(what, "submit the assignment")
        self.assertEqual(when, "at 5pm")

    def test_the_time_comes_first(self):
        what, when = split_when("remind me in 20 minutes to call home")
        self.assertEqual(what, "call home")
        self.assertEqual(when, "in 20 minutes")

    def test_tomorrow(self):
        what, when = split_when("remind me to pay the fee tomorrow")
        self.assertEqual(what, "pay the fee")
        self.assertEqual(when, "tomorrow")

    def test_no_prefix_still_works(self):
        what, when = split_when("submit the assignment at 5pm")
        self.assertEqual(what, "submit the assignment")
        self.assertEqual(when, "at 5pm")

    def test_no_time_leaves_the_whole_line(self):
        what, when = split_when("remind me to submit the assignment")
        self.assertEqual(what, "submit the assignment")
        self.assertEqual(when, "")


class TestStore(unittest.TestCase):
    """The reminders are kept, and they survive a restart."""

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.path = Path(self.folder.name) / "reminders.json"
        self.store = ReminderStore(self.path)

    def tearDown(self):
        self.folder.cleanup()

    def test_a_reminder_is_kept(self):
        self.store.add("submit the assignment", 1000.0)
        self.assertEqual(len(self.store.pending()), 1)

    def test_a_reminder_survives_a_restart(self):
        self.store.add("submit the assignment", 1000.0)
        again = ReminderStore(self.path)
        self.assertEqual(again.pending()[0].text, "submit the assignment")

    def test_a_reminder_that_is_due_is_due(self):
        self.store.add("submit the assignment", 1000.0)
        self.assertEqual(len(self.store.due(2000.0)), 1)
        self.assertEqual(len(self.store.due(500.0)), 0)

    def test_a_reminder_is_said_once(self):
        reminder = self.store.add("submit the assignment", 1000.0)
        self.assertTrue(self.store.complete(reminder.id))
        self.assertEqual(self.store.due(2000.0), [])

    def test_a_reminder_can_be_taken_back(self):
        reminder = self.store.add("submit the assignment", 1000.0)
        self.assertTrue(self.store.remove(reminder.id))
        self.assertEqual(self.store.pending(), [])

    def test_everything_can_be_taken_back(self):
        self.store.add("submit the assignment", 1000.0)
        self.store.clear()
        self.assertEqual(self.store.all(), [])

    def test_an_empty_reminder_is_refused(self):
        with self.assertRaises(ValueError):
            self.store.add("", 1000.0)

    def test_the_same_reminder_twice_is_one_reminder(self):
        first = self.store.add("submit the assignment", 1000.0)
        again = self.store.add("submit the assignment", 1010.0)
        self.assertEqual(first.id, again.id)
        self.assertEqual(len(self.store.pending()), 1)

    def test_a_different_moment_is_a_different_reminder(self):
        self.store.add("submit the assignment", 1000.0)
        self.store.add("submit the assignment", 5000.0)
        self.assertEqual(len(self.store.pending()), 2)

    def test_a_reminder_that_has_been_said_can_be_set_again(self):
        reminder = self.store.add("submit the assignment", 1000.0)
        self.store.complete(reminder.id)
        self.store.add("submit the assignment", 1000.0)
        self.assertEqual(len(self.store.pending()), 1)

    def test_it_says_what_the_student_asked_for(self):
        reminder = self.store.add("submit the ENG 105 assignment", 1000.0)
        self.assertIn("submit the ENG 105 assignment", speakable(reminder))


class TestRemindersPath(unittest.TestCase):
    """The file name must not carry the account name."""

    def test_the_account_name_is_not_in_the_path(self):
        path = reminders_path("/tmp/data", "student@example.com")
        self.assertNotIn("student@example.com", str(path))

    def test_two_accounts_get_two_files(self):
        self.assertNotEqual(
            reminders_path("/tmp/data", "a@example.com"),
            reminders_path("/tmp/data", "b@example.com"),
        )


if __name__ == "__main__":
    unittest.main()
