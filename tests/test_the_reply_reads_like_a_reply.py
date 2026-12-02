"""A reply reads like a reply.

Three things were wrong with the reply under every answer:

* the citation report -- "1/2 citations point at a passage that supports
  the sentence (100%)" -- which is the inside of the answering layer
  and not an answer;
* the name of a thing said twice, because the passage was labelled
  "Your WhatsApp messages" and began with the same words;
* and the record's own note, said twice: the model is shown the note
  and often repeats it, and the note was added again on top of that.

The note is the one that mattered.  The copy the model wrote has no
citation, so the interface warned about a sentence the student did not
need to be warned about, and the reply carried the same two lines
twice.

Run:
    python run_tests.py
"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from campus_pu.config import Settings
from campus_pu.corpus.pipeline import build_corpus
from campus_pu.corpus.store import IndexStore
from campus_pu.grounding.answerer import build_assistant
from campus_pu.llm.provider import ExtractiveProvider
from campus_pu.retrieval.hybrid import HybridRetriever

NOTE = "The exam page of your SIMS could not be read (nothing was found there)."


class TestTheReplyReadsLikeAReply(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        corpus = self.root / "corpus"
        corpus.mkdir()
        (corpus / "cse.txt").write_text(
            "The BSc in CSE programme has 140 credit hours over 8 semesters.",
            encoding="utf-8",
        )
        self.settings = Settings.from_env(root=self.root)
        self.settings.embedding_backend = "hash"
        self.settings.llm_provider = "extractive"
        build_corpus(self.settings)
        store = IndexStore(self.settings)
        retriever = HybridRetriever(store.load(), self.settings)
        self.assistant = build_assistant(
            self.settings, retriever, ExtractiveProvider()
        )
        self.prepared = SimpleNamespace(personal_notes=[NOTE])

    def tearDown(self):
        self._tmp.cleanup()

    def test_a_note_the_model_already_said_is_not_said_again(self):
        """The model is shown the note, and it often repeats it."""

        text = f"Your next exam is CSE437 on 4 January 27 [P6].\n\n{NOTE}"
        carried = self.assistant._carry_the_note(text, self.prepared)
        self.assertEqual(carried.count("could not be read"), 1)

    def test_a_paraphrase_counts_as_the_note(self):
        """A model that repeats the note usually drops the parenthesis."""

        text = (
            "Your next exam is CSE437 on 4 January 27 [P6].\n\n"
            "The exam page of your SIMS could not be read."
        )
        carried = self.assistant._carry_the_note(text, self.prepared)
        self.assertEqual(carried.count("could not be read"), 1)

    def test_a_note_the_model_left_out_is_added(self):
        """The note is the one thing the student can do about it."""

        text = "Your next exam is CSE437 on 4 January 27 [P6]."
        carried = self.assistant._carry_the_note(text, self.prepared)
        self.assertIn(NOTE, carried)

    def test_a_note_is_not_a_sentence_that_carries_no_citation(self):
        """A note about a page that would not open is not a claim.

        It is the record's own words and the interface shows it to the
        student with the connections it belongs to, so counting it as a
        sentence that carried no citation put an orange warning under a
        correct answer -- which reads as though the answer were wrong.
        """

        from campus_pu.grounding.citations import verify_citations

        report = verify_citations(
            "Your next exam is CSE437 on 4 January 27 [P6].\n\n"
            "The exam page of your SIMS could not be read (nothing was found there).",
            {"P6": "CSE437, section 19, 4 January 27 Friday"},
        )
        self.assertEqual(report.uncited_sentences, [])

    def test_a_date_does_not_break_the_sentence(self):
        """A date's full stop is not the end of the sentence.

        The university writes "4 January 27", and the sentence was split
        after "Dec." -- so the claim lost its citation and the citation
        was reported as pointing at nothing.
        """

        from campus_pu.grounding.citations import verify_citations
        from campus_pu.textproc import sentences

        parts = sentences(
            "Your next exam is CSE437 on 4 January 27 Friday [P6]. "
            "It is in Room 217 [P6]."
        )
        self.assertEqual(len(parts), 2)
        self.assertIn("[P6]", parts[0])

        report = verify_citations(
            "Your next exam is CSE437 on 4 January 27 Friday [P6].",
            {"P6": "CSE437, section 19, 4 January 27 Friday"},
        )
        self.assertEqual(report.uncited_sentences, [])
        self.assertEqual(report.total, 1)
        self.assertEqual(report.supported, 1)

    def test_a_real_claim_still_has_to_be_cited(self):
        """The warning is not switched off; it is aimed."""

        from campus_pu.grounding.citations import verify_citations

        report = verify_citations(
            "The tuition fee is 3,000 taka per credit.",
            {"P6": "CSE437, section 19, 4 January 27 Friday"},
        )
        self.assertEqual(len(report.uncited_sentences), 1)

    def test_the_reply_carries_no_citation_report(self):
        """The report is the answering layer's inside voice."""

        web = Path(__file__).resolve().parents[1] / "campus_pu" / "api" / "web"
        js = (web / "app.js").read_text(encoding="utf-8")
        self.assertNotIn("citations point at a passage", js)

    def test_a_name_is_not_said_twice(self):
        """A passage that opens with its own name does not say it twice."""

        web = Path(__file__).resolve().parents[1] / "campus_pu" / "api" / "web"
        js = (web / "app.js").read_text(encoding="utf-8")
        self.assertNotIn("citations point at a passage", js)
        answerer = (
            Path(__file__).resolve().parents[1]
            / "campus_pu"
            / "grounding"
            / "answerer.py"
        ).read_text(encoding="utf-8")
        self.assertIn("excerpt[len(title) :]", answerer)


if __name__ == "__main__":
    unittest.main()
