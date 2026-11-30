"""What matters, out of everything PUPA reads."""

from __future__ import annotations

import datetime
import unittest

from campus_pu.important import (
    THRESHOLD,
    is_university_group,
    triage,
    triage_classroom,
    triage_whatsapp,
)


def _course(name, assignments):
    return {"name": name, "assignments": assignments}


def _work(title, due="", state="not turned in", description=""):
    return {
        "title": title,
        "due": due,
        "submission_state": state,
        "description": description,
        "link": "",
    }


class TestGroups(unittest.TestCase):
    """A group of this university is worth more than any other."""

    def test_a_group_of_the_university(self):
        self.assertTrue(is_university_group("CSE-321 -- Presidency University"))
        self.assertTrue(is_university_group("Department of CSE"))
        self.assertTrue(is_university_group("CSE 5th batch"))

    def test_a_group_of_friends(self):
        self.assertFalse(is_university_group("Weekend plans"))
        self.assertFalse(is_university_group(""))


class TestClassroom(unittest.TestCase):
    """The coursework worth telling the student about."""

    def test_an_exam_notice_is_important(self):
        items = triage_classroom([_course("ENG 105", [_work("Final exam submission")])])
        self.assertEqual(len(items), 1)
        self.assertIn("exam", items[0].why)

    def test_a_reading_is_not(self):
        items = triage_classroom([_course("ENG 105", [_work("Week 1 reading")])])
        self.assertEqual(items, [])

    def test_something_due_tomorrow_is_important_even_without_the_words(self):
        today = datetime.date(2026, 12, 1)
        items = triage_classroom(
            [_course("ENG 105", [_work("Reading", due="2026-12-02")])], today
        )
        self.assertEqual(len(items), 1)
        self.assertIn("due soon", items[0].why)

    def test_something_already_turned_in_is_not_pushed(self):
        today = datetime.date(2026, 12, 1)
        items = triage_classroom(
            [_course("ENG 105", [_work("Reading", due="2026-12-02", state="turned in")])],
            today,
        )
        self.assertEqual(items, [])

    def test_something_overdue_is_important(self):
        today = datetime.date(2026, 12, 1)
        items = triage_classroom(
            [_course("ENG 105", [_work("Reading", due="2026-11-20")])], today
        )
        self.assertEqual(len(items), 1)
        self.assertIn("past its due date", items[0].why)

    def test_the_reason_is_always_given(self):
        items = triage_classroom([_course("ENG 105", [_work("Final exam submission")])])
        self.assertTrue(items[0].why)


class TestWhatsapp(unittest.TestCase):
    """The messages worth telling the student about."""

    def test_an_exam_notice_in_a_university_group(self):
        messages = [
            {
                "id": "1",
                "from": "Teacher",
                "group": "CSE-321 Presidency",
                "text": "The exam schedule has changed, the postponed paper is on Friday.",
            }
        ]
        groups = [{"id": "g1", "name": "CSE-321 Presidency"}]
        items = triage_whatsapp(messages, groups)
        self.assertEqual(len(items), 1)
        self.assertIn("group of this university", items[0].why)

    def test_a_meme_is_not_important(self):
        messages = [{"id": "2", "from": "Friend", "group": "Weekend", "text": "haha lol"}]
        self.assertEqual(triage_whatsapp(messages, [{"id": "g", "name": "Weekend"}]), [])

    def test_a_file_on_a_message_counts(self):
        messages = [
            {
                "id": "3",
                "from": "Teacher",
                "group": "CSE-321",
                "text": "the notice",
                "media": "notice.pdf",
            }
        ]
        items = triage_whatsapp(messages, [{"id": "g", "name": "CSE-321"}])
        self.assertEqual(len(items), 1)
        self.assertIn("file on it", items[0].why)

    def test_an_empty_message_is_not_read(self):
        self.assertEqual(triage_whatsapp([{"id": "4", "text": ""}]), [])


class TestTriage(unittest.TestCase):
    """Everything that matters, most important first."""

    def test_the_important_thing_comes_first(self):
        courses = [_course("ENG 105", [_work("Final exam submission")])]
        messages = [
            {"id": "1", "from": "T", "group": "G", "text": "the exam date is out"}
        ]
        items = triage(courses, messages, [{"id": "g", "name": "G"}])
        self.assertTrue(items)
        self.assertGreaterEqual(items[0].score, THRESHOLD)

    def test_nothing_is_nothing(self):
        self.assertEqual(triage([], [], []), [])


if __name__ == "__main__":
    unittest.main()
