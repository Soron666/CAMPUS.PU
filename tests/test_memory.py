"""The student's own way of speaking."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from campus_pu.memory import (
    CLOSE_MATCH,
    TalkingMemory,
    jaccard,
    memory_path,
    normalise,
    tokens_of,
)


class TestNormalising(unittest.TestCase):
    """A phrase is reduced to the words that matter."""

    def test_case_and_punctuation_go(self):
        self.assertEqual(normalise("Home-Work!"), "home work")

    def test_the_filler_goes(self):
        self.assertEqual(normalise("what is my homework"), "homework")

    def test_a_phrase_of_only_filler_keeps_its_words(self):
        self.assertEqual(normalise("what is it"), "what is it")

    def test_tokens(self):
        self.assertEqual(tokens_of("CSE-401, Software!"), ["cse", "401", "software"])


class TestJaccard(unittest.TestCase):
    """Two sets of words are compared by how much they share."""

    def test_the_same_words(self):
        self.assertEqual(jaccard(["a", "b"], ["a", "b"]), 1.0)

    def test_nothing_in_common(self):
        self.assertEqual(jaccard(["a"], ["b"]), 0.0)

    def test_empty_is_nothing(self):
        self.assertEqual(jaccard([], ["a"]), 0.0)


class TestRemembering(unittest.TestCase):
    """A taught phrase is kept, and is kept again when taught twice."""

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.path = Path(self.folder.name) / "talking.json"
        self.memory = TalkingMemory(self.path)

    def tearDown(self):
        self.folder.cleanup()

    def test_a_phrase_is_kept(self):
        learned = self.memory.remember("hw", "homework")
        self.assertEqual(learned.phrase, "hw")
        self.assertEqual(learned.expansion, "homework")
        self.assertEqual(learned.count, 1)

    def test_teaching_it_twice_counts_it_twice(self):
        self.memory.remember("hw", "homework")
        again = self.memory.remember("hw", "homework")
        self.assertEqual(again.count, 2)
        self.assertEqual(len(self.memory.phrases()), 1)

    def test_a_phrase_without_a_meaning_is_refused(self):
        with self.assertRaises(ValueError):
            self.memory.remember("hw", "")
        with self.assertRaises(ValueError):
            self.memory.remember("", "homework")

    def test_the_file_is_written(self):
        self.memory.remember("hw", "homework")
        self.assertTrue(self.path.exists())
        self.assertIn("hw", self.path.read_text(encoding="utf-8"))

    def test_it_survives_a_restart(self):
        self.memory.remember("hw", "homework")
        again = TalkingMemory(self.path)
        self.assertEqual(again.recall("hw"), "homework")

    def test_a_damaged_file_is_not_fatal(self):
        self.path.write_text("{not json", encoding="utf-8")
        memory = TalkingMemory(self.path)
        self.assertEqual(memory.summary(), [])


class TestRecalling(unittest.TestCase):
    """A phrase is found exactly, and then closely."""

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.memory = TalkingMemory(Path(self.folder.name) / "talking.json")
        self.memory.remember("home work", "homework")
        self.memory.remember("hw", "homework")

    def tearDown(self):
        self.folder.cleanup()

    def test_an_exact_phrase(self):
        self.assertEqual(self.memory.recall("hw"), "homework")

    def test_an_exact_phrase_ignores_case_and_punctuation(self):
        self.assertEqual(self.memory.recall("HW!"), "homework")

    def test_a_close_phrase(self):
        self.assertEqual(self.memory.recall("homeworks"), "homework")

    def test_a_different_thing_is_not_recalled(self):
        self.assertIsNone(self.memory.recall("attendance"))

    def test_a_different_subject_is_not_recalled(self):
        # "assignment" and "attend" are two different subjects, and
        # matching one to the other would be worse than asking again.
        self.assertIsNone(self.memory.recall("attendance"))

    def test_nothing_recalls_nothing(self):
        self.assertIsNone(self.memory.recall(""))


class TestExpanding(unittest.TestCase):
    """A message is read through the learned phrases."""

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.memory = TalkingMemory(Path(self.folder.name) / "talking.json")
        self.memory.remember("hw", "homework")
        self.memory.remember("hw due", "homework due")

    def tearDown(self):
        self.folder.cleanup()

    def test_the_phrase_is_replaced(self):
        self.assertEqual(
            self.memory.expand("show me my hw please"), "show me my homework please"
        )

    def test_the_longest_phrase_goes_first(self):
        self.assertEqual(self.memory.expand("hw due"), "homework due")

    def test_the_rest_of_the_message_is_left_alone(self):
        self.assertEqual(
            self.memory.expand("what hw is due"), "what homework is due"
        )

    def test_an_empty_message(self):
        self.assertEqual(self.memory.expand(""), "")


class TestForgetting(unittest.TestCase):
    """A phrase can be unlearned, and forgetting really forgets."""

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.path = Path(self.folder.name) / "talking.json"
        self.memory = TalkingMemory(self.path)

    def tearDown(self):
        self.folder.cleanup()

    def test_one_phrase_can_be_forgotten(self):
        self.memory.remember("hw", "homework")
        self.assertTrue(self.memory.forget("hw"))
        self.assertEqual(self.memory.summary(), [])

    def test_forgetting_one_that_is_not_there(self):
        self.assertFalse(self.memory.forget("hw"))

    def test_clearing_forgets_everything(self):
        self.memory.remember("hw", "homework")
        self.memory.remember("cg", "cgpa")
        self.memory.clear()
        self.assertEqual(self.memory.summary(), [])
        self.assertEqual(TalkingMemory(self.path).summary(), [])


class TestTheFileName(unittest.TestCase):
    """The account's name is not put into a file name."""

    def test_the_name_is_not_in_the_path(self):
        path = memory_path("/data", "Md.Ragib Shriyer Soron")
        self.assertNotIn("Ragib", str(path))
        self.assertTrue(str(path).endswith(".json"))

    def test_two_accounts_get_two_files(self):
        one = memory_path("/data", "one")
        two = memory_path("/data", "two")
        self.assertNotEqual(one, two)


class TestTheCloseMatchBar(unittest.TestCase):
    """The bar for a close match is a high one, on purpose."""

    def test_it_is_strict(self):
        self.assertGreaterEqual(CLOSE_MATCH, 0.75)


if __name__ == "__main__":
    unittest.main()
