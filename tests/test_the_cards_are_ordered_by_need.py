"""The cards are ordered by what the student needs now.

The list under "What matters right now" was ordered by the score, and
the score is a sum of named weights: a message that mentions an exam is
worth seven.  So a message from last month about marks sat at the top of
the list, above the assignment that is due tomorrow.

These are the rules that put the clock first.
"""

from __future__ import annotations

import datetime
import unittest

from campus_pu.important import triage


def _ago(**kwargs) -> str:
    """A time that is that long ago, as the phone writes it."""

    moment = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(**kwargs)
    return moment.isoformat().replace("+00:00", "Z")


def _course(title: str, due: str, state: str = "not turned in") -> list[dict]:
    return [
        {
            "id": "885773961745",
            "name": "263 CSE437.19 Machine Learning",
            "assignments": [
                {
                    "title": title,
                    "due": due,
                    "submission_state": state,
                }
            ],
        }
    ]


def _message(identifier: str, sender: str, text: str, when: str) -> dict:
    return {
        "id": identifier,
        "from": sender,
        "group": "CSE-437",
        "text": text,
        "timestamp": when,
    }


_GROUPS = [{"id": "g", "name": "CSE-437"}]


class TestTheOrder(unittest.TestCase):
    """The clock decides what is first."""

    def test_work_due_today_is_ahead_of_a_message_from_last_week(self):
        today = datetime.date.today()
        found = triage(
            _course("Assignment 1", today.isoformat()),
            [_message("old", "A teacher", "the exam is on Friday", _ago(days=9))],
            _GROUPS,
            today=today,
        )
        self.assertEqual(len(found), 2)
        self.assertIn("Assignment 1", found[0].title)

    def test_a_fresh_message_is_ahead_of_an_old_one(self):
        found = triage(
            None,
            [
                _message("old", "A teacher", "the exam is on Friday", _ago(days=30)),
                _message("new", "B teacher", "the exam is on Friday", _ago(hours=1)),
            ],
            _GROUPS,
        )
        self.assertEqual(found[0].title, "CSE-437: B teacher")

    def test_work_that_has_been_turned_in_is_not_needed_now(self):
        today = datetime.date.today()
        found = triage(
            _course("Final exam submission", today.isoformat(), state="turned in"),
            [_message("new", "B teacher", "the exam is on Friday", _ago(hours=1))],
            _GROUPS,
            today=today,
        )
        self.assertEqual(found[0].title, "CSE-437: B teacher")

    def test_the_need_travels_with_the_item(self):
        today = datetime.date.today()
        found = triage(_course("Assignment 1", today.isoformat()), None, None, today=today)
        self.assertGreater(found[0].need, 0)
        self.assertIn("need", found[0].to_dict())

    def test_a_message_with_no_time_is_the_oldest_thing_there_is(self):
        found = triage(
            None,
            [_message("m1", "A teacher", "the exam is on Friday", "")],
            _GROUPS,
        )
        self.assertEqual(len(found), 1)


if __name__ == "__main__":
    unittest.main()
