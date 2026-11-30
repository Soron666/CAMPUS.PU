"""What PUPA has been doing, said out loud."""

from __future__ import annotations

import unittest

from campus_pu import announce as announce_api


class TestWhatGrew(unittest.TestCase):
    """Only the growth is spoken of."""

    def test_new_assignments_are_announced(self):
        found = announce_api.from_counts(
            {"classroom": {"assignments": 3}},
            {"classroom": {"assignments": 1}},
        )
        self.assertEqual(len(found), 1)
        self.assertIn("2 assignments", found[0].text)
        self.assertIn("Google Classroom", found[0].text)

    def test_nothing_new_says_nothing(self):
        found = announce_api.from_counts(
            {"classroom": {"assignments": 3}},
            {"classroom": {"assignments": 3}},
        )
        self.assertEqual(found, [])

    def test_the_first_look_announces_everything(self):
        found = announce_api.from_counts({"whatsapp": {"messages": 12}}, {})
        self.assertEqual(len(found), 1)
        self.assertIn("12 messages", found[0].text)

    def test_one_of_something_is_singular(self):
        found = announce_api.from_counts({"calendar": {"events": 1}}, {})
        self.assertIn("1 event", found[0].text)

    def test_several_measures_are_all_named(self):
        found = announce_api.from_counts(
            {"classroom": {"courses": 2, "assignments": 5}}, {}
        )
        self.assertIn("2 courses", found[0].text)
        self.assertIn("5 assignments", found[0].text)


class TestWhatCouldNotBeRead(unittest.TestCase):
    """A source that could not be read is said so."""

    def test_a_broken_source_is_announced(self):
        found = announce_api.still_connected({"whatsapp": {"documents": -1}}, {})
        self.assertEqual(len(found), 1)
        self.assertIn("could not read", found[0].text)

    def test_a_source_that_was_already_broken_is_not_repeated(self):
        found = announce_api.still_connected(
            {"whatsapp": {"documents": -1}}, {"whatsapp": {"documents": -1}}
        )
        self.assertEqual(found, [])

    def test_a_healthy_source_says_nothing(self):
        found = announce_api.still_connected({"whatsapp": {"messages": 3}}, {})
        self.assertEqual(found, [])


class TestWhatWasLearned(unittest.TestCase):
    """A new piece of shorthand is said out loud."""

    def test_the_phrase_is_named(self):
        found = announce_api.learned("hw", "homework")
        self.assertIn("hw", found.text)
        self.assertIn("homework", found.text)

    def test_a_number_of_phrases(self):
        self.assertIn("3 new ways", announce_api.learned_many(3).text)
        self.assertIn("new way", announce_api.learned_many(1).text)


class TestTheSummary(unittest.TestCase):
    """One line about what PUPA can see."""

    def test_the_sources_are_named(self):
        text = announce_api.summary(
            {"classroom": {"courses": 3}, "whatsapp": {"messages": 8}}
        )
        self.assertIn("Google Classroom", text)
        self.assertIn("WhatsApp", text)
        self.assertIn("3 courses", text)

    def test_nothing_is_said_honestly(self):
        text = announce_api.summary({})
        self.assertIn("nothing of yours yet", text)

    def test_the_digest_joins_the_announcements(self):
        found = announce_api.from_counts({"calendar": {"events": 2}}, {})
        self.assertIn("2 events", announce_api.digest(found))

    def test_an_empty_digest_is_empty(self):
        self.assertEqual(announce_api.digest([]), "")


if __name__ == "__main__":
    unittest.main()
