"""A group has a name, and a number is not a name.

The student asked for the names of their WhatsApp groups instead of the
numbers, and the numbers came from two places:

* **The bridge could not tell a group from a one-to-one chat** when the
  group's identifier had lost its ``@g.us`` suffix.  It wrote the
  identifier where the name of the group should have been -- and, when
  the message carried no name of its own, where the name of whoever sent
  it should have been.  So the student read "120363427483115102" as a
  person.
* **The phone does not always know the name of a group.**  The
  identifier was written down in its place, and a list of groups could
  hold a column of numbers where the names of their groups should be.

Both are the same rule: **an identifier is never a name.**  Where there
is no name to be found there is *no name*, which is better than a number.

Run:
    python run_tests.py
"""

from __future__ import annotations

import unittest

from campus_pu.commands import Records, _messages, _the_newest_message
from campus_pu.important import triage_whatsapp
from campus_pu.integrations.whatsapp import (
    group_name,
    group_names,
    is_group_identifier,
    normalise,
    sender_name,
)

#: A group's identifier, with and without its suffix.
IDENTIFIER = "120363427483115102"
SUFFIXED = IDENTIFIER + "@g.us"

#: The name the student knows one of their groups by.
THE_NAME = "CSE437-19 (Machine Learning)"


class TestWhatIsAnIdentifier(unittest.TestCase):
    """A group identifier is a number, and a phone number is not one."""

    def test_a_group_identifier_is_recognised(self):
        self.assertTrue(is_group_identifier(IDENTIFIER))
        self.assertTrue(is_group_identifier(SUFFIXED))

    def test_a_phone_number_is_not_a_group_identifier(self):
        self.assertFalse(is_group_identifier("01712345678"))
        self.assertFalse(is_group_identifier("241000001@s.whatsapp.net"))
        self.assertFalse(is_group_identifier("241000001"))

    def test_nothing_is_not_a_group_identifier(self):
        self.assertFalse(is_group_identifier(""))
        self.assertFalse(is_group_identifier("   "))


class TestTheNamesOfTheGroups(unittest.TestCase):
    """The list of the groups holds names, not numbers."""

    def test_a_group_keeps_its_name(self):
        names = group_names([{"id": SUFFIXED, "name": THE_NAME}])
        self.assertEqual(names[SUFFIXED], THE_NAME)

    def test_a_group_whose_name_is_its_identifier_has_no_name(self):
        """The phone did not say what the group is called."""

        names = group_names([{"id": SUFFIXED, "name": SUFFIXED}])
        self.assertNotIn(SUFFIXED, names)

    def test_a_group_with_no_name_at_all_has_no_name(self):
        names = group_names([{"id": SUFFIXED}])
        self.assertNotIn(SUFFIXED, names)


class TestTheNameOfTheGroup(unittest.TestCase):
    """The name of the group a message was sent in."""

    def setUp(self):
        self.names = group_names(
            [
                {"id": SUFFIXED, "name": THE_NAME},
                {"id": "120363319322748575@g.us", "name": "120363319322748575@g.us"},
            ]
        )

    def test_a_message_that_carries_the_name_keeps_it(self):
        message = {"from": "Soron", "group": "CSE403-17", "group_id": ""}
        self.assertEqual(group_name(message, self.names), "CSE403-17")

    def test_a_message_with_only_the_identifier_is_given_the_name(self):
        message = {"from": "Soron", "group": SUFFIXED, "group_id": SUFFIXED}
        self.assertEqual(group_name(message, self.names), THE_NAME)

    def test_the_identifier_is_looked_up_with_and_without_its_suffix(self):
        message = {"from": "Soron", "group": "", "group_id": IDENTIFIER}
        self.assertEqual(group_name(message, self.names), THE_NAME)

    def test_the_identifier_in_the_sender_s_place_is_looked_up_too(self):
        """The bridge could not tell a group from a chat, so it wrote the
        group's identifier where the sender's name goes."""

        message = {"from": IDENTIFIER, "group": "", "group_id": ""}
        self.assertEqual(group_name(message, self.names), THE_NAME)

    def test_a_group_that_has_not_been_named_has_no_name(self):
        """Where there is no name to be found there is no name."""

        message = {"from": "Soron", "group": "120363999999999999@g.us"}
        self.assertEqual(group_name(message, self.names), "")


class TestTheNameOfTheSender(unittest.TestCase):
    """The name of the person who sent a message."""

    def test_a_person_keeps_their_name(self):
        message = {"from": "Md.shahidul Islam Shaheen", "group": "CSE403-17"}
        self.assertEqual(sender_name(message), "Md.shahidul Islam Shaheen")

    def test_a_group_identifier_is_not_a_person(self):
        """It was written in the sender's place, and the student read it
        as a person."""

        message = {"from": IDENTIFIER, "group": "", "group_id": ""}
        self.assertEqual(sender_name(message), "someone in the group")

    def test_a_message_from_a_group_whose_sender_is_not_known(self):
        message = {"from": "", "group": "CSE403-17", "group_id": "1"}
        self.assertEqual(sender_name(message), "someone in the group")

    def test_a_private_message_with_no_sender_is_a_contact(self):
        message = {"from": "", "group": "", "group_id": ""}
        self.assertEqual(sender_name(message), "a contact")

    def test_a_full_stop_is_not_a_person(self):
        """The phone writes a full stop as the name of whoever posted a
        message under a group's own identity, and a student should read
        "someone in the group" there and not a full stop."""

        message = {"from": ".", "group": "CSE401-19", "group_id": ""}
        self.assertEqual(sender_name(message), "someone in the group")
        private = {"from": "...", "group": "", "group_id": ""}
        self.assertEqual(sender_name(private), "a contact")

    def test_the_caller_may_say_what_an_unknown_sender_is(self):
        message = {"from": "", "group": "", "group_id": ""}
        self.assertEqual(sender_name(message, "someone"), "someone")


class TestTheRecord(unittest.TestCase):
    """What is kept is a name, and never an identifier."""

    def setUp(self):
        self.names = group_names([{"id": SUFFIXED, "name": THE_NAME}])

    def test_the_group_is_kept_by_its_name(self):
        kept = normalise([{"id": "1", "from": "Soron", "group": SUFFIXED}], self.names)
        self.assertEqual(kept[0]["group"], THE_NAME)

    def test_an_identifier_is_never_kept_as_the_group(self):
        kept = normalise([{"id": "1", "from": "Soron", "group": SUFFIXED}], {})
        self.assertEqual(kept[0]["group"], "")
        self.assertNotIn(IDENTIFIER, kept[0]["group"])

    def test_the_sender_is_never_kept_as_an_identifier(self):
        kept = normalise(
            [{"id": "1", "from": IDENTIFIER, "group": "", "group_id": ""}], self.names
        )
        self.assertEqual(kept[0]["from"], "someone in the group")
        self.assertNotIn(IDENTIFIER, kept[0]["from"])


class TestWhatTheStudentReads(unittest.TestCase):
    """The list of what matters names the group, not the number."""

    def test_the_title_carries_the_name_of_the_group(self):
        messages = [
            {
                "id": "1",
                "from": IDENTIFIER,
                "group": "",
                "group_id": "",
                "text": "the exam schedule has changed, the paper is on Friday",
            }
        ]
        groups = [{"id": SUFFIXED, "name": THE_NAME}]
        items = triage_whatsapp(messages, groups)
        self.assertTrue(items)
        self.assertNotIn(IDENTIFIER, items[0].title)
        self.assertIn(THE_NAME, items[0].title)

    def test_a_message_whose_sender_is_known_is_named_by_its_group(self):
        messages = [
            {
                "id": "1",
                "from": "Md.shahidul Islam Shaheen",
                "group": "CSE403-17",
                "text": "the exam schedule has changed, the paper is on Friday",
            }
        ]
        items = triage_whatsapp(messages, [{"id": "g", "name": "CSE403-17"}])
        self.assertIn("CSE403-17", items[0].title)
        self.assertIn("Md.shahidul Islam Shaheen", items[0].title)


class TestWhatTheCommandsSay(unittest.TestCase):
    """The messages the commands show name the person, not a number."""

    def _records(self, message):
        return Records(messages=[message])

    def test_the_newest_message_names_the_person(self):
        records = self._records(
            {
                "id": "1",
                "from": IDENTIFIER,
                "group": "",
                "group_id": "",
                "text": "the paper is on Friday",
                "timestamp": "2026-12-01T10:00:00Z",
            }
        )
        said = _the_newest_message(records)
        self.assertNotIn(IDENTIFIER, said)

    def test_the_message_list_names_the_person(self):
        records = self._records(
            {
                "id": "1",
                "from": IDENTIFIER,
                "group": "CSE403-17",
                "group_id": "",
                "text": "the paper is on Friday",
                "timestamp": "2026-12-01T10:00:00Z",
            }
        )
        said = _messages(records).text
        self.assertNotIn(IDENTIFIER, said)


if __name__ == "__main__":
    unittest.main()
