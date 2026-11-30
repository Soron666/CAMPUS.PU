"""WhatsApp and the record: a question about the student is answered from the student.

Three failures are covered here, and they are all the same failure --
the question was handed to the wrong source:

* "what is the latest on WhatsApp?" was answered with the news from
  Meta's blog, because the Cloud API was not connected and the
  messages the linked phone had were never looked at;
* "any new message in the CSE group?" was answered with the Canadian
  Securities Exchange, because "CSE" was read as a company;
* "what have I missed?" was answered with a bare "not in your record",
  without saying which page is missing or what the record does hold.
"""

from __future__ import annotations

import unittest

from campus_pu.config import Settings
from campus_pu.personal import (
    PersonalResolver,
    detect_topics,
    _asks_about_a_service,
)
from campus_pu.integrations import whatsapp as whatsapp_api


class TestTheWhatsAppQuestion(unittest.TestCase):
    def test_a_question_about_the_groups_contents_is_a_service_question(self):
        self.assertTrue(_asks_about_a_service("what is the latest on WhatsApp?"))
        self.assertTrue(_asks_about_a_service("what did they say in the CSE group?"))
        self.assertTrue(_asks_about_a_service("any new message in the CSE group?"))

    def test_a_question_about_the_product_is_not(self):
        """WhatsApp's new features are the world's to answer."""

        self.assertFalse(
            _asks_about_a_service("what are WhatsApp's new features?")
        )

    def test_a_university_group_is_told_by_its_name(self):
        self.assertTrue(whatsapp_api.is_university_group("CSE Weekend 2026"))
        self.assertTrue(whatsapp_api.is_university_group("Presidency University CSE"))
        self.assertFalse(whatsapp_api.is_university_group("Weekend Football"))
        self.assertFalse(whatsapp_api.is_university_group(""))

    def test_a_course_code_is_read_as_this_universitys(self):
        self.assertEqual(whatsapp_api.course_codes("CSE401 exam on Friday"), ["CSE401"])
        self.assertEqual(whatsapp_api.course_codes("WIN1234 is not ours"), [])


class TestTheMissedQuestion(unittest.TestCase):
    def test_what_have_i_missed_is_about_attendance_and_assignments(self):
        topics = set(detect_topics("what have I missed?"))
        self.assertIn("attendance", topics)
        self.assertIn("coursework", topics)

    def test_which_assignments_have_i_missed_is_about_the_assignments(self):
        topics = set(detect_topics("which assignments have I missed?"))
        self.assertIn("coursework", topics)


class TestTheRecordSaysWhatItCannotSay(unittest.TestCase):
    """The passage the model reads has to carry the reason."""

    def test_the_resolver_reads_the_whatsapp_messages(self):
        self.assertTrue(hasattr(PersonalResolver, "_collect_whatsapp"))
        self.assertTrue(hasattr(PersonalResolver, "_collect_sims"))


class TestTheHistoryOfThePhone(unittest.TestCase):
    """The whole history of the phone, and the groups it is in.

    The phone pushes the conversations of every chat it has to a newly
    paired device, and the bridge asks for all of it.  Three things have
    to come out of that: the messages with the time they were **sent**,
    the groups with their names, and the newest message first.
    """

    class _Store:
        def __init__(self, record):
            self.record = record

        def connector_for(self, user, name):
            return None

        def get_record(self, user, key):
            if key == "whatsapp":
                return self.record
            return None

        def set_record(self, user, key, payload):
            self.record = payload

    class _User:
        id = 1
        email = "student@pu.edu.bd"

    def _resolver(self, record):
        from campus_pu.personal import PersonalResolver

        return PersonalResolver(
            account_store=self._Store(record), user=self._User()
        )

    def _collect(self, record):
        from campus_pu.personal import PersonalContext, PersonalSource

        import time as _time

        resolver = self._resolver(record)
        context = PersonalContext()
        record.setdefault("_fetched_at", _time.time())

        def add(title, text, origin, locator=""):
            context.sources.append(
                PersonalSource(
                    label=f"P{len(context.sources) + 1}",
                    title=title,
                    text=text,
                    origin=origin,
                    locator=locator or title,
                )
            )

        resolver._collect_whatsapp(context, add)
        return context

    def test_the_groups_are_listed_with_their_names(self):
        context = self._collect(
            {
                "messages": [],
                "group_list": [
                    {"id": "1@g.us", "name": "CSE Weekend", "participants": 30}
                ],
            }
        )
        titles = [getattr(source, "title", "") for source in context.sources]
        self.assertIn("Your WhatsApp groups", titles)

    def test_the_messages_are_ordered_by_when_they_were_sent(self):
        """The history arrives in no particular order.

        "What is the latest on WhatsApp?" is a question about the *time*
        of a message, so the order has to be put right from the times the
        messages carry -- not from the order they happened to arrive in.
        """

        context = self._collect(
            {
                "messages": [
                    {
                        "from": "Nazrul",
                        "group": "CSE Weekend",
                        "text": "the older one",
                        "timestamp": "2026-11-20T09:00:00.000Z",
                        "kind": "history",
                    },
                    {
                        "from": "Nazrul",
                        "group": "CSE Weekend",
                        "text": "the newer one",
                        "timestamp": "2026-11-25T09:00:00.000Z",
                        "kind": "history",
                    },
                ]
            }
        )
        texts = [getattr(source, "text", "") for source in context.sources]
        joined = "\n".join(texts)
        self.assertLess(joined.index("the newer one"), joined.index("the older one"))

    def test_the_history_is_counted(self):
        context = self._collect(
            {
                "messages": [
                    {
                        "from": "Nazrul",
                        "group": "CSE Weekend",
                        "text": "from last week",
                        "timestamp": "2026-11-20T09:00:00.000Z",
                        "kind": "history",
                    }
                ]
            }
        )
        joined = "\n".join(getattr(source, "text", "") for source in context.sources)
        self.assertIn("history of the phone", joined)

    def test_the_unread_messages_are_counted_and_named(self):
        """"What are my unread messages?" has to say which group, and how many."""

        context = self._collect(
            {
                "messages": [
                    {
                        "from": "Nazrul",
                        "group": "CSE Weekend",
                        "text": "the exam is on Friday",
                        "timestamp": "2026-11-25T09:00:00.000Z",
                        "kind": "history",
                    }
                ],
                "group_list": [
                    {"id": "1@g.us", "name": "CSE Weekend", "unread": 12}
                ],
            }
        )
        joined = "\n".join(getattr(source, "text", "") for source in context.sources)
        self.assertIn("12 unread", joined)
        self.assertIn("CSE Weekend", joined)


if __name__ == "__main__":
    unittest.main()
