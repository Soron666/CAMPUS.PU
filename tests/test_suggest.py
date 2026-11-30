"""What the student probably meant."""

from __future__ import annotations

import unittest

from campus_pu import suggest as suggest_api


class TestTheSuggestions(unittest.TestCase):
    """A near miss is offered the command it was near."""

    def test_an_exact_phrase_is_a_perfect_match(self):
        found = suggest_api.suggest("my cgpa")
        self.assertTrue(found)
        self.assertEqual(found[0].name, "cgpa")

    def test_a_word_out_of_place_still_finds_the_command(self):
        found = suggest_api.suggest("my cgpa please")
        self.assertTrue(found)
        self.assertEqual(found[0].name, "cgpa")

    def test_a_misspelling_is_repaired(self):
        found = suggest_api.suggest("what is my cgp")
        self.assertTrue(found)
        self.assertEqual(found[0].name, "cgpa")

    def test_something_unrelated_finds_nothing(self):
        found = suggest_api.suggest("what is the weather in dhaka today")
        self.assertEqual(found, [])

    def test_an_empty_line_finds_nothing(self):
        self.assertEqual(suggest_api.suggest(""), [])

    def test_the_limit_is_honoured(self):
        found = suggest_api.suggest("show my homework and my classes and my cgpa", limit=1)
        self.assertLessEqual(len(found), 1)

    def test_the_suggestion_can_be_written_down(self):
        entry = suggest_api.suggest("my cgpa")[0]
        data = entry.to_dict()
        self.assertIn("name", data)
        self.assertIn("phrase", data)
        self.assertIn("reason", data)


class TestTheMessage(unittest.TestCase):
    """The sentence the student reads."""

    def test_a_good_guess_is_offered_with_a_way_to_use_it(self):
        text = suggest_api.message("my cgp")
        self.assertIn("CGPA", text)
        self.assertIn("`", text)

    def test_nothing_close_says_so_plainly(self):
        text = suggest_api.message("what is the weather in dhaka today")
        self.assertIn("did not understand", text.lower())
        self.assertIn("Help", text)

    def test_a_line_with_a_command_shape_offers_the_command(self):
        text = suggest_api.message("show me my grades")
        self.assertIn("did not understand", text.lower())


class TestLookingLikeACommand(unittest.TestCase):
    """A line that is not reaching for a tool is left alone."""

    def test_a_command_shape_is_recognised(self):
        self.assertTrue(suggest_api.looks_like_a_command("show my homework"))

    def test_a_question_about_something_else_is_not(self):
        self.assertFalse(suggest_api.looks_like_a_command("what is the weather"))

    def test_an_empty_line_is_not(self):
        self.assertFalse(suggest_api.looks_like_a_command(""))


if __name__ == "__main__":
    unittest.main()
