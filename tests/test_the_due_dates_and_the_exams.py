"""Three assignments due tomorrow and two exams on Friday.

The student said: *"i have 3 assignment due tommory and 2 exams at 18
dec why it says nothing due fix it"*.

Two things were wrong, and they were two separate things:

* **The classroom writes the days around today by name.**  Its own page
  says "Tomorrow, 6:00 AM", and the date was not read at all, so three
  assignments were not due anything as far as the assistant was
  concerned.
* **An exam is not an assignment.**  The two exams on 18 December are in
  the student's own register and not in the classroom, and a command
  that says what is due only looked in the classroom.  The university
  also writes its dates in two digits -- "18 Dec, 26" -- and that was
  not read either.

These are the tests that say so.

Run:
    python run_tests.py
"""

from __future__ import annotations

import datetime
import tempfile
import unittest
from pathlib import Path

from campus_pu import commands


def _tomorrow() -> str:
    """The day after today, in the classroom's own spelling."""

    when = datetime.date.today() + datetime.timedelta(days=1)
    return when.strftime("%d %b").lstrip("0")


class TestTheDatesAreRead(unittest.TestCase):
    """A date that is not read is a piece of work nobody is told about."""

    def test_tomorrow_is_read(self):
        """The classroom's own page writes "Tomorrow, 6:00 AM"."""

        today = datetime.date.today()
        self.assertEqual(
            commands.as_date("Tomorrow, 6:00 AM"),
            today + datetime.timedelta(days=1),
        )

    def test_today_is_read(self):
        self.assertEqual(commands.as_date("Today, 6:00 AM"), datetime.date.today())

    def test_yesterday_is_read(self):
        self.assertEqual(
            commands.as_date("Yesterday, 6:00 AM"),
            datetime.date.today() - datetime.timedelta(days=1),
        )

    def test_a_due_in_front_of_the_day_is_read(self):
        self.assertEqual(
            commands.as_date("due Tomorrow"),
            datetime.date.today() + datetime.timedelta(days=1),
        )

    def test_a_two_digit_year_is_read(self):
        """The university writes the year in two digits: "18 Dec, 26"."""

        self.assertEqual(
            commands.as_date("18 Dec, 26"), datetime.date(2026, 12, 18)
        )

    def test_a_two_digit_year_with_the_day_first_is_read(self):
        self.assertEqual(
            commands.as_date("18 December, 26"), datetime.date(2026, 12, 18)
        )

    def test_a_four_digit_year_is_read(self):
        self.assertEqual(
            commands.as_date("18 Dec 2026"), datetime.date(2026, 12, 18)
        )

    def test_a_year_the_student_will_live_to_see_is_read(self):
        """A date of the next decade is not a date of this one."""

        self.assertEqual(
            commands.as_date("18 Dec, 30"), datetime.date(2030, 12, 18)
        )

    def test_nothing_is_not_a_date(self):
        self.assertIsNone(commands.as_date(""))
        self.assertIsNone(commands.as_date("whenever"))


class TestDueHoldsBoth(unittest.TestCase):
    """An exam is not an assignment, and both are due."""

    def _records(self):
        records = commands.Records()
        records.courses = [
            {
                "id": "c1",
                "name": "CSE403-17 Internet and Web Technologies",
                "section": "17",
                "teacher": "a teacher",
                "assignments": [
                    {
                        "title": "Assignment 3",
                        "due": "Tomorrow, 6:00 AM",
                        "state": "CREATED",
                        "link": "",
                    },
                    {
                        "title": "Assignment 2",
                        "due": _tomorrow(),
                        "state": "CREATED",
                        "link": "",
                    },
                ],
                "error": "",
            }
        ]
        when = datetime.date.today() + datetime.timedelta(days=7)
        records.exams = [
            {
                "code": "CSE403",
                "section": "17",
                "date": when.strftime("%d %b, %y").lstrip("0"),
                "start": "08:00 am",
                "end": "10:00 am",
                "room": "614",
                "campus": "Gulshan",
                "faculty": "a teacher",
            }
        ]
        return records

    def test_the_assignments_are_listed(self):
        result = commands.BY_NAME["due"].run(self._records())
        self.assertIn("Assignment 3", result.text)
        self.assertIn("Assignment 2", result.text)

    def test_the_exam_is_listed(self):
        """The exam is in the register and not in the classroom, and the
        two are told about in the same answer."""

        result = commands.BY_NAME["due"].run(self._records())
        self.assertIn("CSE403-17 exam", result.text)
        self.assertIn("room 614", result.text)

    def test_the_answer_says_where_it_came_from(self):
        result = commands.BY_NAME["due"].run(self._records())
        self.assertIn("Google Classroom and the register", result.source)

    def test_nothing_is_due_says_so(self):
        records = commands.Records()
        records.courses = []
        result = commands.BY_NAME["due"].run(records)
        self.assertIn("Nothing is due in the next seven days.", result.text)


class TestTheRegisterIsRead(unittest.TestCase):
    """The exam rows are read out of the student's own register."""

    def setUp(self):
        from campus_pu.accounts import AccountStore
        from campus_pu.personal import PersonalResolver

        folder = Path(tempfile.mkdtemp())
        self.store = AccountStore(folder / "accounts.db", master_key=folder / "master.key")
        self.user = self.store.create_user(
            name="Soron", email="one@pu.edu.bd", password="hunter2hunter2"
        )
        self.store.set_record(
            self.user,
            "sims",
            {
                "facts": [
                    {
                        "section": "exam",
                        "label": (
                            "Course: CSE403; Section: 17; Day: Friday; "
                            "date: 18 Dec, 26; Start: 08:00 am; End: 10:00 am; "
                            "Room: 614; Campus: Gulshan; Faculty: a teacher"
                        ),
                    }
                ]
            },
        )
        self.resolver = PersonalResolver(account_store=self.store, user=self.user)

    def tearDown(self):
        self.store.close()

    def test_the_exam_row_is_read(self):
        rows = self.resolver._exam_rows()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["code"], "CSE403")
        self.assertEqual(rows[0]["section"], "17")
        self.assertEqual(rows[0]["date"], "18 Dec, 26")
        self.assertEqual(rows[0]["room"], "614")
        self.assertEqual(rows[0]["campus"], "Gulshan")

    def test_the_two_digit_year_of_the_exam_is_a_date(self):
        rows = self.resolver._exam_rows()
        self.assertEqual(
            commands.as_date(rows[0]["date"]), datetime.date(2026, 12, 18)
        )


if __name__ == "__main__":
    unittest.main()
