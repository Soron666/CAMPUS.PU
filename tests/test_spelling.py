"""A word the student spelled differently is the same word.

Students type "couse" for "course" and "semister" for "semester".  Refusing
the question over the spelling is refusing an answer the corpus holds.

The tests here check the four rules that keep the repair from turning into
a guessing machine:

1. A word the corpus holds is left alone.
2. The replacement has to be close: a word of five letters or more, at most
   two letters different, and a transposition counts as one.
3. The replacement has to be clear: the commonest word at the smallest
   distance, and common enough by far that the choice is not a coin toss.
4. A stop word is never repaired -- it is absent from the index only
   because the index drops stop words, and repairing "which" turns the
   question into a different question.

The vocabulary in the tests is held in *stems*, because that is what the
index holds and what the repair works on.
"""

from __future__ import annotations

import unittest

from campus_pu.spelling import Vocabulary, build_vocabulary, word_distance
from campus_pu.textproc import stem


#: The words a corpus of university documents holds, and how many
#: passages each of them is in.
WORDS = {
    "course": 40,
    "coursework": 3,
    "campus": 20,
    "semester": 30,
    "schedule": 25,
    "register": 18,
    "exam": 45,
    "examination": 30,
    "credit": 22,
    "tuition": 15,
    "library": 26,
    "address": 9,
    "success": 7,
    "receive": 11,
    "science": 14,
    "requirement": 12,
}


def make_vocabulary() -> Vocabulary:
    """The corpus vocabulary, in the stems the index holds."""

    return build_vocabulary(
        {stem(word): count for word, count in WORDS.items()}
    )


class TestWordDistance(unittest.TestCase):
    """How many letters differ."""

    def test_the_same_word_is_zero(self):
        self.assertEqual(word_distance("course", "course"), 0)

    def test_one_letter_is_one(self):
        self.assertEqual(word_distance("couse", "course"), 1)

    def test_a_swapped_pair_is_one_edit(self):
        self.assertEqual(word_distance("recieve", "receive"), 1)
        self.assertEqual(word_distance("adress", "address"), 1)

    def test_an_added_letter_is_one(self):
        self.assertEqual(word_distance("scheduel", "schedul"), 1)


class TestTheRepair(unittest.TestCase):
    """What a misspelling is repaired to."""

    def setUp(self):
        self.vocabulary = make_vocabulary()

    def test_a_word_the_corpus_holds_is_left_alone(self):
        self.assertEqual(self.vocabulary.repair("course"), "course")
        self.assertEqual(self.vocabulary.repair("exam"), "exam")

    def test_a_misspelling_is_repaired(self):
        cases = {
            "couse": "course",
            "semister": "semester",
            "scheul": stem("schedule"),
            "examn": "exam",
            "credts": "credit",
            "tution": "tuition",
            "librari": stem("library"),
            "receiv": stem("receive"),
            "adress": "address",
            "sucess": "success",
            "sceince": "science",
        }
        for wrong, right in cases.items():
            self.assertEqual(self.vocabulary.repair(wrong), right, wrong)

    def test_a_short_word_is_left_alone(self):
        """One letter is most of a four-letter word."""

        self.assertEqual(self.vocabulary.repair("cgpa"), "cgpa")
        self.assertEqual(self.vocabulary.repair("cat"), "cat")

    def test_a_word_with_a_number_in_it_is_not_a_misspelling(self):
        self.assertEqual(self.vocabulary.repair("cse322"), "cse322")

    def test_a_stop_word_is_never_repaired(self):
        """"Which" is a word of the language.

        It is absent from the index only because the index drops the stop
        words, and repairing it turned a question about a credit
        distribution into a question about a "while" distribution.
        """

        self.assertEqual(self.vocabulary.repair("which"), "which")
        self.assertEqual(self.vocabulary.repair("there"), "there")
        self.assertEqual(self.vocabulary.repair("these"), "these")

    def test_a_word_nothing_matches_is_left_alone(self):
        self.assertEqual(self.vocabulary.repair("zxcvbnm"), "zxcvbnm")

    def test_a_coin_toss_is_not_guessed(self):
        """Two close words that are both common are a tie.

        "cortse" is two letters from "course" and two letters from
        "cortex", and the vocabulary below holds both of them equally
        often, so the choice would be a guess -- and a guess retrieves
        the wrong document.
        """

        vocabulary = build_vocabulary({"course": 10, "cortex": 10})
        self.assertEqual(vocabulary.repair("cortse"), "cortse")

    def test_a_rare_word_is_not_suggested(self):
        """A word in one passage is a coincidence, not a word."""

        vocabulary = build_vocabulary({"register": 20, "reggister": 1})
        self.assertEqual(vocabulary.repair("reggister"), "reggister")


class TestTheExpansion(unittest.TestCase):
    """The repair is an addition, not a replacement."""

    def setUp(self):
        self.vocabulary = make_vocabulary()

    def test_a_misspelling_is_kept_and_the_repair_is_added(self):
        self.assertEqual(
            self.vocabulary.expand(["couse"]), ["couse", "course"]
        )

    def test_a_word_the_corpus_holds_is_not_doubled(self):
        self.assertEqual(self.vocabulary.expand(["course"]), ["course"])

    def test_the_order_is_kept(self):
        self.assertEqual(
            self.vocabulary.expand(["my", "couse", "semister"]),
            ["my", "couse", "course", "semister", "semester"],
        )


class TestTheVocabulary(unittest.TestCase):
    """The vocabulary is the index's own."""

    def test_the_words_and_their_frequencies_are_kept(self):
        vocabulary = make_vocabulary()
        self.assertIn("course", vocabulary)
        self.assertNotIn("zxcvbnm", vocabulary)
        self.assertEqual(vocabulary.frequency("course"), 40)

    def test_the_commonest_of_the_close_words_wins(self):
        """Two words at the same distance: the commoner one is the answer.

        "cregit" is one letter from "credit" and one letter from
        "crebit".  The distance is a tie, and the frequency breaks it.
        """

        vocabulary = build_vocabulary({"credit": 40, "crebit": 5})
        self.assertEqual(vocabulary.repair("cregit"), "credit")


class TestTheQuestionTheModelReads(unittest.TestCase):
    """The question the model is given may only be repaired by one typo.

    The retrieval may widen the search by two letters -- a wrong extra
    passage costs nothing.  The question is not a passage: it is the
    student's own sentence, and repairing it two letters away turns it
    into a different question.

    "What is the weather in Dhaka today?" was asked as "What is the
    water in Dhaka today?" -- the corpus is a university corpus, so it
    holds no "weather", and it holds "water", two letters away.  The
    model then reported, faithfully, that it could not find the weather
    in Dhaka, because it had been asked about the water.
    """

    def setUp(self):
        self.vocabulary = build_vocabulary(
            {stem(word): count for word, count in WORDS.items()}
        )

    def test_a_one_typo_question_is_repaired(self):
        repaired = self.vocabulary.repair_text(
            "Which courses did I pass in the last semister?"
        )
        self.assertIn("semester", repaired)

    def test_a_word_the_corpus_does_not_hold_is_not_replaced(self):
        """Two edits away is a different word, not a typo."""

        vocabulary = build_vocabulary({"water": 20, "schedule": 20})
        self.assertEqual(
            vocabulary.repair_text("What is the weather in Dhaka today?"),
            "What is the weather in Dhaka today?",
        )

    def test_the_retrieval_may_still_widen_by_two(self):
        """The search for documents is not the question."""

        vocabulary = build_vocabulary({"water": 20})
        self.assertEqual(vocabulary.repair("weather"), "water")
        self.assertEqual(vocabulary.expand(["weather"]), ["weather", "water"])


if __name__ == "__main__":
    unittest.main()
