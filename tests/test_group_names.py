"""The name of a WhatsApp group, when the message carries only its id.

A message out of the phone's history carries the group's **identifier**:
"120363430327722567@g.us".  An identifier is not a name.  The student
cannot look it up, and it says nothing about which class the message was
about -- so the "Worth knowing" list said "12036343027722567@g.us:
Joyanto Karmakar" instead of the name of the group the student knows.

What is checked here:

* the names are read out of the group list, by identifier;
* a message that carries only an identifier is given the name;
* a message that already carries the name keeps it;
* the triage that tells the student what matters says the **name**.
"""

from __future__ import annotations

import unittest

from campus_pu.integrations import whatsapp
from campus_pu.important import triage_whatsapp

GROUPS = [
    {"id": "120363430277225567@g.us", "name": "CSE401-19 (Software Engineering)"},
    {"id": "120363306838002156@g.us", "name": "General"},
]


class TestTheNames(unittest.TestCase):
    """The names of the groups, by their identifiers."""

    def test_the_names_are_read_out_of_the_group_list(self):
        names = whatsapp.group_names(GROUPS)
        self.assertEqual(names["120363430277225567@g.us"], "CSE401-19 (Software Engineering)")

    def test_a_group_without_a_name_is_not_named(self):
        names = whatsapp.group_names([{"id": "1@g.us", "name": ""}])
        self.assertEqual(names, {})

    def test_a_message_with_only_an_identifier_is_given_the_name(self):
        names = whatsapp.group_names(GROUPS)
        message = {"group": "120363430277225567@g.us", "group_id": "120363430277225567@g.us"}
        self.assertEqual(
            whatsapp.group_name(message, names), "CSE401-19 (Software Engineering)"
        )

    def test_a_message_that_has_the_name_keeps_it(self):
        names = whatsapp.group_names(GROUPS)
        message = {"group": "PU Weekend and Evening Batch"}
        self.assertEqual(whatsapp.group_name(message, names), "PU Weekend and Evening Batch")

    def test_a_message_with_neither_is_a_one_to_one_chat(self):
        names = whatsapp.group_names(GROUPS)
        self.assertEqual(whatsapp.group_name({"from": "Soron"}, names), "")


class TestTheTriage(unittest.TestCase):
    """What the student is told about, and under what name."""

    def test_the_group_is_named_not_numbered(self):
        messages = [
            {
                "id": "1",
                "from": "Joyanto Karmakar",
                "group": "120363430277225567@g.us",
                "group_id": "120363430277225567@g.us",
                "text": "The final exam submission deadline is tomorrow.",
            }
        ]
        items = triage_whatsapp(messages, GROUPS)
        self.assertEqual(len(items), 1)
        self.assertIn("CSE401-19 (Software Engineering)", items[0].title)
        self.assertNotIn("@g.us", items[0].title)

    def test_a_group_of_this_university_is_still_recognised_by_its_id(self):
        """The identifier is not a name, but it is still this university's."""

        messages = [
            {
                "id": "1",
                "from": "Teacher",
                "group": "120363430277225567@g.us",
                "group_id": "120363430277225567@g.us",
                "text": "The exam schedule has changed.",
            }
        ]
        items = triage_whatsapp(messages, GROUPS)
        self.assertEqual(len(items), 1)
        self.assertIn("group of this university", items[0].why)


if __name__ == "__main__":
    unittest.main()
