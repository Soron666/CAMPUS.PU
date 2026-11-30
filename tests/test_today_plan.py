"""The one-stop commands, and the reminder that comes out of the record.

Three things are checked here:

  * **Today** answers with the day: the classes that are left, the work
    that is waiting, the reminders, the things worth knowing and the
    unread count -- and a section whose source could not be read says
    so rather than looking like an empty day.
  * **Plan** is made in code from the deadlines the student actually
    has, grouped by day, nearest first.
  * **A reminder about something the student already has** takes its
    time from the record's own due date.  A reminder about anything
    else is still refused, because a reminder that fires at the wrong
    moment is worse than no reminder.
"""

from __future__ import annotations

import datetime
import unittest

from campus_pu.commands import (
    COMMANDS,
    Records,
    find_deadline,
)


def _command(name: str):
    return next(item for item in COMMANDS if item.name == name)


def _record(**kwargs) -> Records:
    return Records(**kwargs)


class TestToday(unittest.TestCase):
    """The one-stop answer."""

    def test_the_classes_of_the_day_are_named(self):
        today = datetime.date.today()
        records = _record(
            events=[
                {
                    "title": "CSE401 Lab",
                    "start": f"{today.isoformat()}T14:00:00+06:00",
                    "location": "Room 301",
                    "meet_link": "",
                }
            ]
        )
        answer = _command("today").run(records)
        self.assertIn("CSE401 Lab", answer.text)
        self.assertIn("14:00", answer.text)
        self.assertIn("Room 301", answer.text)

    def test_the_work_that_is_waiting_is_named(self):
        yesterday = datetime.date.today() - datetime.timedelta(days=1)
        records = _record(
            courses=[
                {
                    "name": "CSE401",
                    "assignments": [
                        {
                            "title": "Lab report 3",
                            "due": yesterday.isoformat(),
                            "state": "NOT_TURNED_IN",
                            "course": "CSE401",
                        }
                    ],
                }
            ]
        )
        answer = _command("today").run(records)
        self.assertIn("Lab report 3", answer.text)
        self.assertIn("late", answer.text)

    def test_the_work_that_is_waiting_is_not_work_that_is_done(self):
        today = datetime.date.today().isoformat()
        records = _record(
            courses=[
                {
                    "name": "CSE401",
                    "assignments": [
                        {
                            "title": "Handed in already",
                            "due": today,
                            "state": "TURNED_IN",
                            "course": "CSE401",
                        }
                    ],
                }
            ]
        )
        answer = _command("today").run(records)
        self.assertNotIn("Handed in already", answer.text)

    def test_a_source_that_could_not_be_read_says_so(self):
        records = _record(unread_sources=["Google Classroom"])
        answer = _command("today").run(records)
        self.assertIn("not connected", answer.text)

    def test_the_reminders_and_the_unread_count_are_in_it(self):
        records = _record(
            groups=[{"name": "CSE401 batch", "unread": 3}],
            reminders=[
                {
                    "text": "submit the ENG 105 assignment",
                    "at": datetime.datetime.now().timestamp(),
                    "done": False,
                }
            ],
        )
        answer = _command("today").run(records)
        self.assertIn("submit the ENG 105 assignment", answer.text)
        self.assertIn("3 unread", answer.text)

    def test_an_empty_day_says_it_is_empty(self):
        answer = _command("today").run(_record())
        self.assertIn("Nothing is on your record", answer.text)


class TestPlan(unittest.TestCase):
    """The week, laid out by deadline."""

    def test_the_deadlines_are_grouped_by_day_and_nearest_first(self):
        today = datetime.date.today()
        soon = (today + datetime.timedelta(days=2)).isoformat()
        later = (today + datetime.timedelta(days=5)).isoformat()
        records = _record(
            courses=[
                {
                    "name": "CSE401",
                    "assignments": [
                        {
                            "title": "Quiz 2",
                            "due": later,
                            "state": "NOT_TURNED_IN",
                            "course": "CSE401",
                        },
                        {
                            "title": "Lab report 3",
                            "due": soon,
                            "state": "NOT_TURNED_IN",
                            "course": "CSE401",
                        },
                    ],
                }
            ]
        )
        answer = _command("plan").run(records)
        self.assertIn("Lab report 3", answer.text)
        self.assertIn("Quiz 2", answer.text)
        self.assertLess(
            answer.text.index("Lab report 3"),
            answer.text.index("Quiz 2"),
            "the nearest deadline comes first",
        )

    def test_work_that_is_turned_in_is_not_in_the_plan(self):
        today = datetime.date.today().isoformat()
        records = _record(
            courses=[
                {
                    "name": "CSE401",
                    "assignments": [
                        {
                            "title": "Already handed in",
                            "due": today,
                            "state": "TURNED_IN",
                            "course": "CSE401",
                        }
                    ],
                }
            ]
        )
        answer = _command("plan").run(records)
        self.assertNotIn("Already handed in", answer.text)

    def test_a_week_with_nothing_due_says_so(self):
        answer = _command("plan").run(_record())
        self.assertIn("Nothing is due in the next seven days", answer.text)

    def test_the_plan_offers_a_reminder_for_the_nearest_one(self):
        today = datetime.date.today()
        soon = (today + datetime.timedelta(days=2)).isoformat()
        records = _record(
            courses=[
                {
                    "name": "CSE401",
                    "assignments": [
                        {
                            "title": "Lab report 3",
                            "due": soon,
                            "state": "NOT_TURNED_IN",
                            "course": "CSE401",
                        }
                    ],
                }
            ]
        )
        answer = _command("plan").run(records)
        self.assertIn("remind me about the Lab report 3", answer.text)


class TestTheDeadlineInTheRecord(unittest.TestCase):
    """Which thing the student is talking about."""

    def setUp(self) -> None:
        today = datetime.date.today()
        self.due = today + datetime.timedelta(days=2)
        self.records = _record(
            courses=[
                {
                    "name": "CSE401",
                    "assignments": [
                        {
                            "title": "Lab report 3",
                            "due": self.due.isoformat(),
                            "state": "NOT_TURNED_IN",
                            "course": "CSE401",
                        },
                        {
                            "title": "Quiz 2",
                            "due": (today + datetime.timedelta(days=5)).isoformat(),
                            "state": "NOT_TURNED_IN",
                            "course": "CSE401",
                        },
                    ],
                }
            ]
        )

    def test_the_named_thing_is_found(self):
        found = find_deadline(self.records, "the lab report 3")
        self.assertIsNotNone(found)
        self.assertEqual(found[0], "Lab report 3")
        self.assertEqual(found[1], self.due)

    def test_the_nearest_deadline_is_the_one_that_is_found(self):
        found = find_deadline(self.records, "lab report")
        self.assertIsNotNone(found)
        self.assertEqual(found[0], "Lab report 3")

    def test_a_thing_that_is_not_in_the_record_is_not_found(self):
        self.assertIsNone(find_deadline(self.records, "the hostel fee"))

    def test_nothing_at_all_is_not_found(self):
        self.assertIsNone(find_deadline(self.records, ""))
        self.assertIsNone(find_deadline(self.records, "the"))


class TestTheDayIsTheStudentsDay(unittest.TestCase):
    """Today means the student's today, not Greenwich's."""

    def test_today_is_the_local_day(self):
        from campus_pu.commands import _today

        self.assertEqual(_today(), datetime.datetime.now().date())


if __name__ == "__main__":
    unittest.main()
