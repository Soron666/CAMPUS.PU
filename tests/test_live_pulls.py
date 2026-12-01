"""The live pulls, and what the classroom's posts are worth.

Every pull is live: the classroom, the calendar, the phone and the
student's own record are read again for every question, and the kept
copy is only the fallback.  These are the tests for that rule and for
the two things it was asked for:

* a question about a **post** -- "CSE437 final exam syllabus" -- is
  answered from the post and not from the exam schedule;
* "classroom new" shows what the teacher posted, and the page's own
  furniture is not a post.
"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from campus_pu.accounts import AccountStore
from campus_pu.integrations import google_pages
from campus_pu.integrations import whatsapp_link as link_api
from campus_pu.personal import PersonalResolver, detect_topics


# ----------------------------------------------------------------------
# helpers
# ----------------------------------------------------------------------


def make_store() -> AccountStore:
    folder = Path(tempfile.mkdtemp())
    return AccountStore(folder / "accounts.db", master_key=folder / "master.key")


def make_user(store: AccountStore):
    return store.create_user(
        name="Soron", email="s@pu.edu.bd", password="hunter2hunter2"
    )


#: A classroom with one course, one piece of coursework and two posts --
#: the kind of announcement a teacher writes before an exam.
CLASSROOM = {
    "courses": [
        {
            "id": "c1",
            "name": "263 CSE437.19 Machine Learning",
            "section": "19",
            "teacher": "Sheikh Hasanul Banna",
            "assignments": [
                {"title": "Lab 3", "due": "2026-11-20", "state": ""},
            ],
            "posts": [
                {
                    "kind": "announcement",
                    "title": "CSE437 Final Exam Syllabus and Suggestions:",
                    "author": "Sheikh Hasanul Banna",
                    "date": "Oct 5",
                    "text": (
                        "CSE437 Final Exam Syllabus and Suggestions:\n"
                        "Total 5 Questions. Answer any 4.\n"
                        "Each question has two parts (a, b)."
                    ),
                },
                {
                    "kind": "material",
                    "title": "Lecture Slide 4 and 5",
                    "author": "Sheikh Hasanul Banna",
                    "date": "Nov 20",
                    "text": "",
                },
            ],
        }
    ],
    "_fetched_at": 0,
}


class StubResolver(PersonalResolver):
    """A resolver whose classroom and phone are fixed readings.

    The live readings are the point of the change, so they are stubbed
    rather than mocked away: the resolver still decides what to read and
    when, and the test says what the reading brought back.
    """

    def __init__(self, *args, classroom=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.classroom = classroom
        self.classroom_reads = 0

    def _fetch_classroom_record(self):
        self.classroom_reads += 1
        if self.classroom is None:
            return None
        record = dict(self.classroom)
        record["_fetched_at"] = 1.0
        return record


class FakeLink:
    """A bridge that holds some messages and some groups."""

    def __init__(self, messages, groups):
        self.messages = list(messages)
        self.groups = list(groups)

    def all_messages(self):
        return list(self.messages)

    def status(self):
        return SimpleNamespace(group_list=list(self.groups))


# ----------------------------------------------------------------------
# the bridge
# ----------------------------------------------------------------------


class TestTheBridgeIsReadWithoutConsuming(unittest.TestCase):
    """A live reading must not take the messages away from the refresher.

    ``new_messages`` moves the reading position forward, so a live
    reading that used it would leave the record empty for ever: the
    refresher would find nothing new and the assistant would go quiet.
    """

    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        self.link = link_api.WhatsAppLink.__new__(link_api.WhatsAppLink)
        self.link.root = self.folder
        self.link.message_file = self.folder / "messages.jsonl"
        self.link._read_at = 0
        self.link.message_file.write_text(
            "\n".join(
                json.dumps(item)
                for item in (
                    {"id": "m1", "from": "a", "text": "the sheet is here"},
                    {"id": "m2", "from": "b", "text": "the class is at ten"},
                )
            )
            + "\n",
            encoding="utf-8",
        )

    def test_the_same_messages_are_read_twice(self):
        first = self.link.all_messages()
        second = self.link.all_messages()
        self.assertEqual(len(first), 2)
        self.assertEqual(first, second)

    def test_the_refresher_still_sees_them(self):
        self.link.all_messages()
        fresh = self.link.new_messages()
        self.assertEqual(len(fresh), 2, "the live reading took the messages away")

    def test_a_half_written_line_is_skipped(self):
        with self.link.message_file.open("a", encoding="utf-8") as handle:
            handle.write('{"id": "m3", "text": "not fin')
        messages = self.link.all_messages()
        self.assertEqual(len(messages), 2)


# ----------------------------------------------------------------------
# the classroom
# ----------------------------------------------------------------------


class TestTheClassroomPosts(unittest.TestCase):
    """A post is what the teacher wrote, and it is read apart."""

    def test_an_announcement_is_read_apart(self):
        post = google_pages._post(
            {
                "text": (
                    "Post by Sheikh Hasanul Banna Sheikh Hasanul Banna "
                    "Created Oct 5 Oct 5 more_vert More options Class Test 1"
                ),
                "body": "Class Test 1 Date and Time: 9 October 2026, class time.",
                "heading": "Post by Sheikh Hasanul Banna",
                "when": "Oct 5",
                "title": "Class Test 1",
                "kind": "",
            }
        )
        self.assertIsNotNone(post)
        self.assertEqual(post["author"], "Sheikh Hasanul Banna")
        self.assertEqual(post["date"], "Oct 5")
        self.assertEqual(post["title"], "Class Test 1")
        self.assertNotIn("more_vert", post["text"])

    def test_a_material_has_a_name_and_no_message_of_its_own(self):
        post = google_pages._post(
            {
                "text": (
                    'book Material: "Lecture Slide 4" Sheikh Hasanul Banna '
                    "posted a new material: Lecture Slide 4 Created Nov 20 Nov 20"
                ),
                "body": (
                    'Material: "Lecture Slide 4" Sheikh Hasanul Banna posted '
                    "a new material: Lecture Slide 4 Created Nov 20 Nov 20"
                ),
                "heading": 'Material: "Lecture Slide 4"',
                "when": "Nov 20",
                "title": "",
                "kind": "",
            }
        )
        self.assertIsNotNone(post)
        self.assertEqual(post["title"], "Lecture Slide 4")
        self.assertEqual(post["author"], "Sheikh Hasanul Banna")
        self.assertEqual(post["date"], "Nov 20")
        self.assertEqual(post["text"], "")

    def test_the_page_furniture_is_not_a_post(self):
        for heading, body in (
            ("", "More options"),
            ("No class comments", "No class comments"),
        ):
            post = google_pages._post(
                {
                    "text": "more_vert More options",
                    "body": body,
                    "heading": heading,
                    "when": "",
                    "title": "",
                    "kind": "",
                }
            )
            self.assertIsNone(post, f"{heading!r} was taken for a post")

    def test_a_course_is_found_by_the_code_the_question_names(self):
        entry = {"name": "263 CSE437.19 Machine Learning", "section": "19"}
        self.assertTrue(google_pages.course_is(entry, "CSE437"))
        self.assertTrue(google_pages.course_is(entry, "CSE437.19"))
        self.assertFalse(google_pages.course_is(entry, "CSE403"))


class TestTheClassroomIsPulledLive(unittest.TestCase):
    """The classroom is read now, and its posts are part of the answer."""

    def setUp(self):
        self.store = make_store()
        self.user = make_user(self.store)

    def test_the_posts_are_in_the_passage(self):
        resolver = StubResolver(
            account_store=self.store, user=self.user, classroom=CLASSROOM
        )
        context = resolver.collect("What has CSE437 posted?")
        passage = "\n".join(source.text for source in context.sources)
        self.assertIn("CSE437 Final Exam Syllabus and Suggestions", passage)
        self.assertIn("Lecture Slide 4 and 5", passage)
        self.assertIn("Sheikh Hasanul Banna", passage)

    def test_a_question_about_a_syllabus_pulls_the_classroom(self):
        # The question names no post and no assignment: it names a
        # course, and a course is what a post belongs to.
        self.assertIn("coursework", detect_topics("CSE437 final exam syllabus"))
        resolver = StubResolver(
            account_store=self.store, user=self.user, classroom=CLASSROOM
        )
        resolver.collect("CSE437 final exam syllabus")
        self.assertEqual(resolver.classroom_reads, 1)

    def test_a_question_that_matches_a_post_pulls_the_classroom(self):
        resolver = StubResolver(
            account_store=self.store, user=self.user, classroom=CLASSROOM
        )
        context = resolver.collect("total 5 questions answer any 4")
        self.assertTrue(
            any("Google Classroom" in source.title for source in context.sources),
            "the classroom was not in the answer",
        )

    def test_the_kept_copy_is_used_when_the_reading_fails(self):
        self.store.set_record(self.user, "classroom", CLASSROOM)
        resolver = StubResolver(
            account_store=self.store, user=self.user, classroom=None
        )
        context = resolver.collect("What has CSE437 posted?")
        passage = "\n".join(source.text for source in context.sources)
        self.assertIn("CSE437 Final Exam Syllabus and Suggestions", passage)
        self.assertTrue(
            any("older reading" in note for note in context.notes),
            "the student was not told that this is an older reading",
        )


# ----------------------------------------------------------------------
# the phone
# ----------------------------------------------------------------------


class TestThePhoneIsPulledLive(unittest.TestCase):
    """The phone is read now, and its messages carry the group's name."""

    def setUp(self):
        self.store = make_store()
        self.user = make_user(self.store)
        # The phone belongs to the account that linked it, and the
        # messages in it are that account's.
        self.store.link_phone(self.user)

    def test_a_message_is_shown_with_the_name_of_its_group(self):
        link = FakeLink(
            [
                {
                    "id": "m1",
                    "from": "Joyanto Karmakar",
                    "group_id": "12036343027722567@g.us",
                    "text": "the CSE402 lab sheet is here",
                    "timestamp": "2026-11-24T09:12:00",
                }
            ],
            [{"id": "12036343027722567@g.us", "name": "CSE402-19"}],
        )
        resolver = PersonalResolver(
            account_store=self.store, user=self.user, whatsapp_link=link
        )
        context = resolver.collect("What did the group say about the lab sheet?")
        passage = "\n".join(source.text for source in context.sources)
        self.assertIn("CSE402-19", passage)
        self.assertNotIn("12036343027722567", passage)


if __name__ == "__main__":
    unittest.main()
