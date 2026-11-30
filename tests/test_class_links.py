"""The class links a teacher sends in a message.

A teacher shares the sheet of the class, or the meeting of the class, or
the Zoom room of the class.  The student wants to be told when one
arrives, wants the notification to be clickable, and wants to be able to
ask for the link afterwards and get it in the chat.

What is checked here:

* the links are found in a message -- a sheet, a meeting, a Zoom room --
  and a link that is *not* one of those is left alone;
* the punctuation of the sentence is not swallowed with the address;
* the same sheet posted twice is one link, not two;
* the links are kept with the student's own record, which is where they
  live afterwards;
* the announcement carries the address, so the notification can be
  clicked and the message in the chat is a real link.
"""

from __future__ import annotations

import time
import unittest

from campus_pu import class_links


class TestTheLinksAreFound(unittest.TestCase):
    """What a teacher sends is found; what is not, is not."""

    def test_a_google_sheet_is_found(self):
        found = class_links.find_links(
            "CSE403 sheet: https://docs.google.com/spreadsheets/d/1AbC_dEf/edit#gid=0"
        )
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0][0], "sheet")
        self.assertIn("docs.google.com/spreadsheets", found[0][1])

    def test_a_google_meet_is_found(self):
        found = class_links.find_links("Class meeting https://meet.google.com/abc-defg-hij")
        self.assertEqual(found[0][0], "meet")

    def test_a_zoom_room_is_found(self):
        found = class_links.find_links(
            "Zoom class: https://us02web.zoom.us/j/98765432101?pwd=xyz"
        )
        self.assertEqual(found[0][0], "zoom")
        self.assertIn("98765432101", found[0][1])

    def test_a_link_that_is_not_a_class_link_is_left_alone(self):
        found = class_links.find_links(
            "See https://arxiv.org/abs/2301.00001 for the paper."
        )
        self.assertEqual(found, [])

    def test_the_sentence_punctuation_is_not_swallowed(self):
        found = class_links.find_links(
            "Join here: https://meet.google.com/abc-defg-hij."
        )
        self.assertEqual(found[0][1], "https://meet.google.com/abc-defg-hij")

    def test_the_links_come_out_in_the_order_they_were_written(self):
        found = class_links.find_links(
            "Meeting https://meet.google.com/aaa-bbb-ccc and the sheet "
            "https://docs.google.com/spreadsheets/d/1XyZ/edit"
        )
        self.assertEqual([kind for kind, _ in found], ["meet", "sheet"])


class TestTheLinksAreKept(unittest.TestCase):
    """They live with the student's own record, and they live once."""

    def test_a_message_gives_a_link_that_says_where_it_came_from(self):
        links = class_links.links_in(
            {
                "text": "sheet https://docs.google.com/spreadsheets/d/1AbC/edit",
                "group": "CSE403 -- Section 17",
                "from": "Dr. Rahman",
                "id": "wamid.ABC123",
                "timestamp": "2026-11-30T09:12:00",
            }
        )
        self.assertEqual(len(links), 1)
        self.assertEqual(links[0].group, "CSE403 -- Section 17")
        self.assertEqual(links[0].sender, "Dr. Rahman")

    def test_the_same_sheet_posted_twice_is_one_link(self):
        first = class_links.links_in({"text": "https://docs.google.com/spreadsheets/d/1AbC/edit"})
        second = class_links.links_in({"text": "https://docs.google.com/spreadsheets/d/1AbC/edit?usp=sharing"})
        kept = class_links.keep([], first + second)
        self.assertEqual(len(kept), 1)

    def test_a_link_already_kept_is_not_kept_again(self):
        first = class_links.links_in({"text": "https://meet.google.com/aaa-bbb-ccc"})
        known = class_links.keep([], first)
        again = class_links.links_in({"text": "https://meet.google.com/aaa-bbb-ccc"})
        self.assertEqual(len(class_links.keep(known, again)), 1)


class TestThePassageAndTheAnnouncement(unittest.TestCase):
    """The student can ask for the link, and can click the notification."""

    def _one_link(self):
        return class_links.keep(
            [],
            class_links.links_in(
                {
                    "text": "Class sheet https://docs.google.com/spreadsheets/d/1AbC/edit",
                    "group": "CSE403",
                    "timestamp": "2026-11-30T09:12:00",
                }
            ),
        )

    def test_the_passage_holds_the_address_itself(self):
        passage = class_links.passage(self._one_link())
        self.assertIn("https://docs.google.com/spreadsheets/d/1AbC/edit", passage)
        self.assertIn("CSE403", passage)

    def test_the_announcement_carries_a_link_to_click(self):
        link = class_links.ClassLink.from_dict(self._one_link()[0])
        announcement = class_links.announcement(link)
        self.assertIn("](", announcement.text)
        self.assertIn(link.url, announcement.text)
        self.assertEqual(class_links.announcement_url(announcement), link.url)

    def test_the_announcement_knows_its_own_address(self):
        link = class_links.ClassLink.from_dict(self._one_link()[0])
        announcement = class_links.announcement(link)
        self.assertEqual(announcement.url, link.url)

    def test_an_announcement_without_a_link_has_no_address(self):
        from campus_pu.announce import Announcement

        plain = Announcement(kind="note", title="A note", text="There is a note.")
        self.assertEqual(class_links.announcement_url(plain), "")


class TestTheAnswerComesFromTheRecord(unittest.TestCase):
    """The link is in the student's own record, and the answer is it."""

    def _resolver(self):
        import tempfile
        from pathlib import Path

        from campus_pu.accounts import AccountStore
        from campus_pu.personal import PersonalResolver

        folder = Path(tempfile.mkdtemp())
        store = AccountStore(folder / "accounts.db", master_key=folder / "master.key")
        user = store.create_user(name="Soron", email="s@pu.edu.bd", password="hunter2hunter2")
        store.connect(user, "whatsapp", secret="", account="+8801", extra={})
        store.set_record(
            user,
            "whatsapp",
            {
                "messages": [
                    {
                        "text": "Class sheet https://docs.google.com/spreadsheets/d/1AbC/edit",
                        "group": "CSE403",
                        "from": "Dr. Rahman",
                        "id": "wamid.1",
                        "timestamp": "2026-11-30T09:12:00",
                    }
                ],
                "_fetched_at": time.time(),
                "class_links": class_links.keep(
                    [],
                    class_links.links_in(
                        {
                            "text": "Class sheet https://docs.google.com/spreadsheets/d/1AbC/edit",
                            "group": "CSE403",
                            "timestamp": "2026-11-30T09:12:00",
                        }
                    ),
                ),
            },
        )
        return PersonalResolver(account_store=store, user=user)

    def test_the_question_is_about_the_student_and_their_own_links(self):
        from campus_pu.personal import detect_topics

        self.assertIn("classlinks", detect_topics("what was the class sheet link?"))

    def test_the_answer_holds_the_address(self):
        resolver = self._resolver()
        context = resolver.collect("what was the class sheet link?")
        text = "\n".join(getattr(item, "text", "") for item in context.sources)
        self.assertIn("https://docs.google.com/spreadsheets/d/1AbC/edit", text)

    def test_a_question_with_no_link_still_gets_an_answer(self):
        import tempfile
        from pathlib import Path

        from campus_pu.accounts import AccountStore
        from campus_pu.personal import PersonalResolver

        folder = Path(tempfile.mkdtemp())
        store = AccountStore(folder / "accounts.db", master_key=folder / "master.key")
        user = store.create_user(name="Soron", email="s@pu.edu.bd", password="hunter2hunter2")
        store.connect(user, "whatsapp", secret="", account="+8801", extra={})
        store.set_record(user, "whatsapp", {"messages": [], "class_links": [], "_fetched_at": time.time()})
        resolver = PersonalResolver(account_store=store, user=user)
        context = resolver.collect("what was the class sheet link?")
        self.assertFalse(context.empty())


if __name__ == "__main__":
    unittest.main()
