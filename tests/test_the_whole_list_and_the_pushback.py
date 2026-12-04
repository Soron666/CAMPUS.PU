"""The whole list is one command, and a pushback is answered by looking again.

The student read the list of what matters, said "that's wrong", and was
answered with the refusal that says the question is outside what this
assistant is for.  These are the rules that stop that from happening:

* a **pushback** is about the last answer, and is never off topic;
* **show all** is a command, and it gives the whole of the list;
* every item of the list, and every notice, carries the address of the
  thing it is about.
"""

from __future__ import annotations

import unittest

from campus_pu import commands, scope
from campus_pu.important import triage_classroom, triage_whatsapp


def _item(title, link="", source="WhatsApp", why="it mentions an exam"):
    return {"title": title, "why": why, "source": source, "link": link}


class TestAPushback(unittest.TestCase):
    """A student who says "that's wrong" is not asking about the weather."""

    def test_a_pushback_is_recognised(self):
        self.assertTrue(scope.is_a_pushback("that's wrong"))
        self.assertTrue(scope.is_a_pushback("That is not right"))
        self.assertTrue(scope.is_a_pushback("that is incorrect"))

    def test_a_question_is_not_a_pushback(self):
        self.assertFalse(scope.is_a_pushback("is my cgpa wrong?"))

    def test_a_pushback_is_never_off_topic(self):
        self.assertFalse(scope.is_off_topic("that's wrong"))
        self.assertFalse(scope.is_off_topic("this is not correct"))

    def test_a_poem_is_still_off_topic(self):
        self.assertTrue(scope.is_off_topic("write me a poem about the rain"))

    def test_a_request_for_everything_is_never_off_topic(self):
        self.assertTrue(scope.asks_for_everything("show all"))
        self.assertTrue(scope.asks_for_everything("show me everything"))
        self.assertFalse(scope.is_off_topic("show all"))


class TestShowAll(unittest.TestCase):
    """Show all is a command, and it gives the whole of the list."""

    def test_show_all_is_matched(self):
        command = commands.match("show all")
        self.assertIsNotNone(command)
        self.assertEqual(command.name, "show_all")

    def test_show_all_gives_every_item(self):
        records = commands.Records()
        records.important = [_item(f"Item {index}") for index in range(12)]
        result = commands.match("show all").run(records)
        for index in range(12):
            self.assertIn(f"Item {index}", result.text)
        self.assertIn("12 things", result.text)

    def test_the_preview_says_how_to_ask_for_the_rest(self):
        records = commands.Records()
        records.important = [_item(f"Item {index}") for index in range(12)]
        result = commands.BY_NAME["important"].run(records)
        self.assertIn("show all", result.text)
        self.assertIn("and 4 more", result.text)

    def test_the_whole_list_carries_the_addresses(self):
        records = commands.Records()
        records.important = [
            _item(
                "Assignment 1",
                link="https://classroom.google.com/c/885773961745",
                source="Google Classroom",
            )
        ]
        result = commands.BY_NAME["important"].full(records)
        self.assertIn("open it", result.text)
        self.assertIn("https://classroom.google.com/c/885773961745", result.text)


class TestTheLinks(unittest.TestCase):
    """Every item carries the address of the thing it is about."""

    def test_a_piece_of_work_carries_the_classroom_page(self):
        courses = [
            {
                "id": "885773961745",
                "name": "263 CSE403.17",
                "assignments": [
                    {
                        "title": "Final exam submission",
                        "due": "2026-12-12",
                        "submission_state": "not turned in",
                        "link": "",
                    }
                ],
            }
        ]
        items = triage_classroom(courses)
        self.assertEqual(
            items[0].link, "https://classroom.google.com/c/885773961745"
        )

    def test_a_message_carries_the_sheet_that_came_with_it(self):
        messages = [
            {"id": "m1", "from": "Teacher", "group": "CSE-321", "text": "the notice"}
        ]
        links = [
            {"url": "https://docs.google.com/spreadsheets/d/abc", "message_id": "m1"}
        ]
        items = triage_whatsapp(messages, [{"id": "g", "name": "CSE-321"}], links)
        self.assertEqual(items[0].link, "https://docs.google.com/spreadsheets/d/abc")

    def test_a_message_without_a_sheet_has_no_address(self):
        messages = [
            {"id": "m1", "from": "Teacher", "group": "CSE-321", "text": "the notice"}
        ]
        items = triage_whatsapp(messages, [{"id": "g", "name": "CSE-321"}])
        self.assertEqual(items[0].link, "")


class TestTheNotices(unittest.TestCase):
    """A notice says what arrived, and opens something."""

    def _course(self):
        return [
            {
                "id": "885773961745",
                "name": "263 CSE403.17",
                "assignments": [
                    {
                        "title": "Assignment on Pathao's Web Technologies",
                        "type": "1",
                        "due": "2026-12-12",
                        "state": "",
                        "submission_state": "not turned in",
                    }
                ],
            }
        ]

    def test_the_work_notice_opens_the_classroom(self):
        records = commands.Records()
        records.courses = self._course()
        found, _state = commands.notices(
            records, {"assignments": {}, "unread": 0, "media": []}
        )
        self.assertEqual(len(found), 1)
        self.assertEqual(
            found[0]["url"], "https://classroom.google.com/c/885773961745"
        )

    def test_the_message_notice_says_what_arrived(self):
        records = commands.Records()
        records.groups = [{"id": "g1", "name": "CSE-437", "unread": 3}]
        records.messages = [
            {
                "id": "m1",
                "from": "Sheikh Hasanul Banna",
                "group": "CSE-437",
                "text": "the exam is at 8",
                "timestamp": "2026-12-04T10:00:00Z",
            }
        ]
        found, _state = commands.notices(
            records, {"assignments": {}, "unread": 0, "media": []}
        )
        self.assertEqual(len(found), 1)
        self.assertIn("3 unread messages", found[0]["title"])
        self.assertIn("Sheikh Hasanul Banna", found[0]["text"])

    def test_a_file_that_arrived_is_a_notice(self):
        records = commands.Records()
        records.media = [{"name": "CSE403.17 marks till mid.pdf", "text": "Mid Exam: 25"}]
        found, _state = commands.notices(
            records, {"assignments": {}, "unread": 0, "media": []}
        )
        self.assertEqual(len(found), 1)
        self.assertIn("CSE403.17 marks till mid.pdf", found[0]["text"])

    def test_the_first_look_does_not_announce_the_files(self):
        records = commands.Records()
        records.media = [{"name": "marks.pdf", "text": "Mid Exam: 25"}]
        found, state = commands.notices(records, {})
        self.assertEqual(found, [])
        self.assertIn("marks.pdf", state["media"])


class TestTheMissedAnswer(unittest.TestCase):
    """What the student has missed is everything, in the order that matters."""

    def test_the_university_groups_come_first(self):
        records = commands.Records()
        records.messages = [
            {
                "id": "1",
                "from": "Friend",
                "group": "Weekend",
                "text": "haha",
                "timestamp": "2026-12-04T12:00:00Z",
            },
            {
                "id": "2",
                "from": "Teacher",
                "group": "CSE-437",
                "text": "the exam is at 8",
                "timestamp": "2026-12-03T12:00:00Z",
            },
        ]
        result = commands.BY_NAME["missing"].run(records)
        self.assertLess(result.text.index("CSE-437"), result.text.index("Weekend"))

    def test_the_files_that_were_read_are_listed(self):
        records = commands.Records()
        records.media = [
            {"name": "marks.pdf", "text": "Mid Exam: 25"},
            {"name": "clip.mp4", "text": "", "note": "That is a video."},
        ]
        result = commands.BY_NAME["missing"].run(records)
        self.assertIn("marks.pdf", result.text)
        self.assertIn("could not read", result.text)

    def test_a_group_of_a_link_is_named(self):
        records = commands.Records()
        records.groups = [{"id": "120363410108310459@g.us", "name": "CSE471-17"}]
        records.class_links = [
            {
                "kind": "meet",
                "url": "https://meet.google.com/jvc-aunv-uax",
                "group": "120363410108310459@g.us",
                "timestamp": "2026-11-26T14:34:21.000Z",
            }
        ]
        result = commands.BY_NAME["missing"].run(records)
        self.assertIn("CSE471-17", result.text)
        self.assertNotIn("120363410108310459", result.text)


if __name__ == "__main__":
    unittest.main()
