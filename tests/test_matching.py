"""Matching a question against the student's own things.

"Did they post the lab manual?" is answered by a message from three days
ago in a group the student is in.  The question says neither "WhatsApp"
nor "message", so the phone was never read and the answer came from the
university's own pages -- or was refused for not being in them.

So the student's own things are matched on their **contents**.  The rule
is deliberately strict, because the other mistake is the worse one: a
question the corpus answers well must not be answered from a coincidence
in a group chat.

What is checked here:

* a message that answers the question is found;
* a message that shares one word with the question is not;
* a question of one word is not matched at all;
* the best match comes first.
"""

from __future__ import annotations

import unittest

from campus_pu import matching


class TestMatching(unittest.TestCase):
    """A question and a thing, and whether the thing answers it."""

    def test_a_message_that_answers_the_question_is_found(self):
        self.assertTrue(
            matching.matches(
                "did they post the lab manual?",
                "The lab manual has been posted, have a look.",
            )
        )

    def test_one_word_in_common_is_a_coincidence(self):
        self.assertFalse(
            matching.matches(
                "did they post the lab manual?",
                "The library closes at eight.",
            )
        )

    def test_a_question_of_one_word_is_not_matched(self):
        """One word is too little to tell a subject from a coincidence.

        The topic words already carry the one-word case -- "attendance?"
        on its own is a student asking about their own attendance -- and
        matching on one word would answer every question with whatever
        happened to contain that word.
        """

        self.assertFalse(matching.matches("attendance?", "Your attendance is 87 percent."))

    def test_a_question_that_needs_both_of_its_words_needs_both(self):
        self.assertFalse(matching.matches("the CSE322 fee", "The CSE403 fee is 4,700."))
        self.assertTrue(matching.matches("the CSE322 fee", "The CSE322 fee is 4,700."))

    def test_the_words_are_stemmed(self):
        self.assertTrue(
            matching.matches(
                "did they post the lab manual?",
                "The lab manuals have been posted.",
            )
        )

    def test_the_best_match_comes_first(self):
        question = "when is the scholarship application deadline?"
        items = [
            "The scholarship deadline is the tenth.",
            "A scholarship for the winter term is open.",
            "The scholarship application deadline is 30 November, and the form is here.",
        ]
        best = matching.best(question, items, lambda item: item)
        self.assertEqual(len(best), 3)
        self.assertIn("30 November", best[0][1])
        #: The score is the share of the question the item holds.
        self.assertEqual(best[0][0], 1.0)
        self.assertLess(best[-1][0], best[0][0])

    def test_nothing_matches_an_empty_question(self):
        self.assertFalse(matching.matches("", "Anything at all."))
        self.assertEqual(matching.best("", ["a", "b"], lambda item: item), [])

    def test_matches_any_looks_at_everything(self):
        self.assertTrue(
            matching.matches_any(
                "the lab manual",
                ["nothing here", "the lab manual is posted"],
            )
        )
        self.assertFalse(matching.matches_any("the lab manual", ["nothing here"]))


if __name__ == "__main__":
    unittest.main()
