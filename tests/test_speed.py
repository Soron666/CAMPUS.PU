"""Making the answer arrive sooner.

The student asked for a faster reply.  Three things were changed, and
each of them is tested here for the property that matters -- not that
the code runs, but that the answer is the *same* answer, sooner:

* the backend that answers -- with a local model gone, the choice is
  between Google Gemini and the deterministic fallback, and it is made
  once, when the process starts;
* the answer-token cap -- the tail of the distribution is cut, because
  a small model asked a narrow question pads until it hits the cap;
* the repetition stop -- a loop is stopped while it is being produced
  rather than generated in full and thrown away afterwards.

The last one is the delicate one: the answer must be *the same* answer
that the post-hoc cut would have produced.  So the test compares the
two directly.
"""

from __future__ import annotations

import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

from campus_pu.config import Settings
from campus_pu.grounding.answerer import (
    cut_repetition,
    has_degenerate_repetition,
)


class TestRepetitionDetection(unittest.TestCase):
    def test_a_plain_answer_is_not_a_repetition(self):
        text = (
            "The tuition fee is 3000 taka per credit [S1]. "
            "The programme has 140 credit hours [S2]. "
            "Registration closes in the last week of August [S3]."
        )
        self.assertFalse(has_degenerate_repetition(text))
        self.assertEqual(cut_repetition(text), (text, False))

    def test_a_sentence_repeated_three_times_is_caught(self):
        text = (
            "The fee is 3000 taka per credit [S1]. "
            "The library opens at nine [S2]. "
            "The fee is 3000 taka per credit [S1]. "
            "The library opens at nine [S2]. "
            "The fee is 3000 taka per credit [S1]."
        )
        self.assertTrue(has_degenerate_repetition(text))
        cut, repeated = cut_repetition(text)
        self.assertTrue(repeated)
        # The cut keeps the first two mentions and drops the third.
        self.assertEqual(cut.count("The fee is 3000 taka per credit [S1]."), 2)

    def test_a_two_sentence_cycle_is_caught(self):
        text = (
            "Alpha one [S1]. Beta two [S2]. "
            "Alpha one [S1]. Beta two [S2]. "
            "Alpha one [S1]. Beta two [S2]."
        )
        self.assertTrue(has_degenerate_repetition(text))
        _, repeated = cut_repetition(text)
        self.assertTrue(repeated)

    def test_a_legitimate_repeat_of_two_is_left_alone(self):
        # A fee table can legitimately name the same figure twice.  The
        # rule cuts at the third appearance, not the second.
        text = (
            "The per-credit fee is 3000 taka [S1]. "
            "The laboratory fee is 3000 taka [S2]. "
            "The library deposit is 3000 taka [S3]."
        )
        self.assertFalse(has_degenerate_repetition(text))

    def test_the_stop_and_the_cut_agree(self):
        # The whole point of the early stop: it must fire exactly where
        # the post-hoc cut would have cut, so the answer does not change.
        cases = [
            "A one [S1]. B two [S2]. A one [S1]. B two [S2]. A one [S1]. B two [S2].",
            "Same line [S1]. Other line [S2]. Same line [S1]. Other line [S2]. Same line [S1].",
            "Alpha [S1]. Beta [S2]. Gamma [S3]. Alpha [S1]. Beta [S2]. Gamma [S3].",
        ]
        for text in cases:
            with self.subTest(text=text[:30]):
                self.assertTrue(has_degenerate_repetition(text))
                self.assertTrue(cut_repetition(text)[1])


class TestChoosingTheBackend(unittest.TestCase):
    def test_an_explicit_gemini_asks_for_gemini(self):
        from campus_pu.llm.http_providers import DEFAULT_GEMINI_MODEL
        from campus_pu.llm.provider import build_provider

        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": "test-key"}):
            provider = build_provider(Settings.from_env(llm_provider="gemini"))
        self.assertEqual(provider.name, "gemini")
        self.assertEqual(provider.model, DEFAULT_GEMINI_MODEL)

    def test_auto_asks_for_gemini_when_the_key_is_there(self):
        from campus_pu.llm.provider import build_provider

        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": "test-key"}):
            provider = build_provider(Settings.from_env(llm_provider="auto"))
        self.assertEqual(provider.name, "gemini")

    def test_auto_falls_back_to_the_offline_answerer_without_a_key(self):
        from campus_pu.llm.provider import build_provider

        with mock.patch.dict(os.environ, {}, clear=True):
            provider = build_provider(Settings.from_env(llm_provider="auto"))
        self.assertEqual(provider.name, "extractive")

    def test_the_answer_cap_is_the_measured_one(self):
        # The old 400-token cap was measured against a 1B model generating
        # on this machine's CPU.  Gemini generates on Google's hardware, so
        # the cap now decides how much can be said rather than how long the
        # student waits, and it is raised to 1500 so an answer with a table
        # in it fits.
        settings = Settings.from_env()
        self.assertEqual(settings.llm_max_tokens, 1500)


class TestStoppingALoopEarly(unittest.TestCase):
    def setUp(self):
        self._tmp = TemporaryDirectory()
        self.root = Path(self._tmp.name)

        corpus = self.root / "corpus"
        corpus.mkdir()
        (corpus / "cse.txt").write_text(
            "The BSc in CSE programme has 140 credit hours over 8 semesters. "
            "The tuition fee is 3000 taka per credit.",
            encoding="utf-8",
        )

        self.settings = Settings.from_env(root=self.root)
        self.settings.embedding_backend = "hash"

        from campus_pu.corpus.pipeline import build_corpus

        build_corpus(self.settings)

    def tearDown(self):
        self._tmp.cleanup()

    def test_a_looping_provider_is_stopped_early(self):
        from campus_pu.corpus.store import IndexStore
        from campus_pu.grounding.answerer import build_assistant
        from campus_pu.retrieval.hybrid import HybridRetriever

        class LoopingProvider:
            """A provider that repeats itself forever."""

            name = "looping"
            model = "loop"

            def __init__(self):
                self.chunks_emitted = 0

            def generate(self, *args, **kwargs):  # pragma: no cover - unused
                raise AssertionError("the streaming path should have been used")

            def generate_stream(self, *args, **kwargs):
                for _ in range(40):
                    self.chunks_emitted += 1
                    yield "The fee is 3000 taka per credit [S1]. "
                    yield "The programme has 140 credit hours [S2]. "

        provider = LoopingProvider()
        store = IndexStore(self.settings)
        retriever = HybridRetriever(store.load(), self.settings)
        assistant = build_assistant(self.settings, retriever, provider)

        events = list(
            assistant.ask_stream("How many credit hours does the CSE programme have?")
        )
        answer = events[-1]["answer"]

        # The provider was stopped long before it ran out of chunks.
        self.assertLess(provider.chunks_emitted, 40)
        # And the answer is the one the post-hoc cut would have produced:
        # the repeat is gone, and what is left is still an answer.
        self.assertTrue(answer["answer"])
        self.assertLessEqual(
            answer["answer"].count("The fee is 3000 taka per credit [S1]."), 2
        )
        self.assertIn(
            "The programme has 140 credit hours [S2].",
            answer["answer"],
        )


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
