"""What PUPA knows about the student herself."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from campus_pu.profile import (
    Profile,
    forgotten_fact,
    name_of,
    profile_path,
    taught_fact,
    value_of,
)


class TestNaming(unittest.TestCase):
    """A fact is filed under a name, and the name is found in the words."""

    def test_a_name_is_a_name(self):
        self.assertEqual(name_of("my name is Rasel"), "name")

    def test_a_semester_is_a_semester(self):
        self.assertEqual(name_of("i am in semester 5"), "semester")

    def test_a_department_is_a_department(self):
        self.assertEqual(name_of("my department is CSE"), "department")

    def test_anything_else_is_named_by_its_own_words(self):
        self.assertEqual(name_of("my hobby is painting"), "hobby")

    def test_the_noise_goes(self):
        self.assertEqual(name_of("that my hobby is painting"), "hobby")

    def test_no_name_is_no_name(self):
        self.assertEqual(name_of("something without a name in it"), "")

    def test_the_value_is_what_came_after_the_is(self):
        self.assertEqual(value_of("my name is Rasel"), "Rasel")

    def test_a_sentence_with_no_is_is_all_value(self):
        self.assertEqual(value_of("i am a night owl"), "i am a night owl")


class TestTeaching(unittest.TestCase):
    """A line of the student's words is either a fact or it is not."""

    def test_remember_that_is_a_fact(self):
        self.assertEqual(
            taught_fact("remember that my name is Rasel"), "my name is Rasel"
        )

    def test_remember_on_its_own_is_a_fact(self):
        self.assertEqual(taught_fact("remember my name is Rasel"), "my name is Rasel")

    def test_a_question_is_not_a_fact(self):
        self.assertIsNone(taught_fact("what does my semester mean"))

    def test_a_line_with_nothing_to_file_is_not_a_fact(self):
        self.assertIsNone(taught_fact("remember that"))

    def test_forgetting_is_recognised(self):
        self.assertEqual(forgotten_fact("forget that my name is Rasel"), "my name is Rasel")

    def test_forgetting_something_else_is_nothing(self):
        self.assertEqual(forgotten_fact("what is my name"), "")


class TestProfile(unittest.TestCase):
    """The profile keeps what the student told it."""

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.path = Path(self.folder.name) / "profile.json"
        self.profile = Profile(self.path)

    def tearDown(self):
        self.folder.cleanup()

    def test_a_fact_is_kept(self):
        self.profile.remember_sentence("my name is Rasel")
        self.assertEqual(self.profile.recall("name"), "Rasel")

    def test_a_fact_is_kept_across_a_restart(self):
        self.profile.remember_sentence("my name is Rasel")
        again = Profile(self.path)
        self.assertEqual(again.recall("name"), "Rasel")

    def test_the_same_fact_twice_is_one_fact(self):
        self.profile.remember("name", "Rasel")
        self.profile.remember("name", "Rasel Islam")
        self.assertEqual(len(self.profile.facts()), 1)
        self.assertEqual(self.profile.recall("name"), "Rasel Islam")
        self.assertEqual(self.profile.facts()[0].count, 2)

    def test_a_fact_can_be_forgotten(self):
        self.profile.remember("name", "Rasel")
        self.assertTrue(self.profile.forget("name"))
        self.assertIsNone(self.profile.recall("name"))
        self.assertFalse(self.profile.forget("name"))

    def test_forgetting_really_forgets(self):
        self.profile.remember("name", "Rasel")
        self.profile.forget("name")
        self.assertEqual(Profile(self.path).facts(), [])

    def test_everything_can_be_forgotten(self):
        self.profile.remember("name", "Rasel")
        self.profile.clear()
        self.assertEqual(self.profile.summary(), [])

    def test_it_describes_what_it_knows(self):
        self.profile.remember("name", "Rasel")
        self.assertIn("your name is Rasel", self.profile.describe())

    def test_an_empty_profile_says_nothing(self):
        self.assertEqual(self.profile.describe(), "")

    def test_a_damaged_file_is_not_a_reason_to_lose_the_feature(self):
        self.path.write_text("{not json", encoding="utf-8")
        profile = Profile(self.path)
        self.assertEqual(profile.facts(), [])
        profile.remember("name", "Rasel")
        self.assertEqual(Profile(self.path).recall("name"), "Rasel")


class TestProfilePath(unittest.TestCase):
    """The file name must not carry the account name."""

    def test_the_account_name_is_not_in_the_path(self):
        path = profile_path("/tmp/data", "student@example.com")
        self.assertNotIn("student@example.com", str(path))
        self.assertTrue(str(path).endswith(".json"))

    def test_two_accounts_get_two_files(self):
        one = profile_path("/tmp/data", "a@example.com")
        two = profile_path("/tmp/data", "b@example.com")
        self.assertNotEqual(one, two)

    def test_the_same_account_gets_the_same_file(self):
        self.assertEqual(
            profile_path("/tmp/data", "a@example.com"),
            profile_path("/tmp/data", "a@example.com"),
        )


if __name__ == "__main__":
    unittest.main()
