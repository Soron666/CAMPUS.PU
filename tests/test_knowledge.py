"""Teaching the assistant things, and learning from being corrected.

The loop being tested is the whole claim of this module: the assistant
answers a question wrongly, the student says so and supplies the right
answer, and from then on the assistant reaches for the correction
instead of refusing.

Two things have to be true for that to be worth anything, and both are
tested here:

* the correction has to become **retrievable**, or the loop is just a
  notepad;
* the correction has to stay **labelled as the student's**, or the
  system has quietly turned a student's guess into an official fact.
"""

from __future__ import annotations

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from campus_pu.config import Settings
from campus_pu.corpus.pipeline import build_corpus
from campus_pu.corpus.store import IndexStore
from campus_pu.grounding.answerer import build_assistant
from campus_pu.knowledge import (
    AUTHORITY_CORRECTION,
    AUTHORITY_SUPPLIED,
    add_correction,
    add_document,
    add_question_pair,
    add_text_document,
    knowledge_summary,
    list_knowledge,
)
from campus_pu.llm.provider import ExtractiveProvider
from campus_pu.retrieval.hybrid import HybridRetriever


class KnowledgeTestCase(unittest.TestCase):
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
        self.settings.llm_provider = "extractive"
        build_corpus(self.settings)

    def tearDown(self):
        self._tmp.cleanup()

    def _assistant(self):
        store = IndexStore(self.settings)
        index = store.load()
        retriever = HybridRetriever(index, self.settings)
        return build_assistant(self.settings, retriever, ExtractiveProvider()), retriever

    def _reindex(self):
        build_corpus(self.settings)


class TestAddingMaterial(KnowledgeTestCase):
    def test_a_document_is_copied_in_and_recorded(self):
        source = self.root / "lecture.txt"
        source.write_text("The CSE department has 21 faculty members.", encoding="utf-8")

        item = add_document(
            self.settings,
            source,
            title="CSE lecture note",
            source="a friend's lecture note",
            supplied_by="Soron",
        )

        self.assertTrue(item.path.exists())
        self.assertTrue(str(item.path).endswith(".txt"))
        self.assertEqual(item.authority, AUTHORITY_SUPPLIED)
        self.assertEqual(item.source, "a friend's lecture note")
        self.assertEqual(item.supplied_by, "Soron")

    def test_the_document_is_actually_retrievable(self):
        source = self.root / "lecture.txt"
        source.write_text(
            "The internal code for the CSE laboratory registration is CSE-LAB-441.",
            encoding="utf-8",
        )
        add_document(self.settings, source, title="Lab registration note")
        self._reindex()

        _, retriever = self._assistant()
        result = retriever.search("What is the CSE laboratory registration code?")

        self.assertTrue(result.sufficient, result.reason)
        self.assertIn(
            "CSE-LAB-441",
            " ".join(hit.chunk.text for hit in result.hits),
        )

    def test_a_question_pair_is_recorded(self):
        item = add_question_pair(
            self.settings,
            question="What is the CSE lab code?",
            answer="CSE-LAB-441.",
            source="the lab notice",
        )

        self.assertTrue(item.path.exists())
        self.assertIn("CSE-LAB-441", item.path.read_text(encoding="utf-8"))
        self.assertIn("The question", item.path.read_text(encoding="utf-8"))

    def test_a_question_pair_needs_both_halves(self):
        with self.assertRaises(ValueError):
            add_question_pair(self.settings, question="What?", answer="  ")


class TestTheBrowserDoor(KnowledgeTestCase):
    """The "Teach it" button in the browser.

    The browser door saves the material and returns.  If it does not also
    rebuild the index, the door opens onto nothing: the interface says
    "the index is being rebuilt now", and the next question is told the
    corpus does not know, because nothing was rebuilt.  That is exactly
    what happened, and the message made it invisible.
    """

    def setUp(self):
        super().setUp()
        # The door rebuilds the index in a background thread.  In the
        # tests that thread would still be running when the temporary
        # directory is deleted, so it is replaced with a recorder.
        import campus_pu.knowledge as knowledge

        self._rebuilds: list[bool] = []
        self._original_rebuild = knowledge.rebuild_index
        knowledge.rebuild_index = lambda settings: self._rebuilds.append(True)

    def tearDown(self):
        import campus_pu.knowledge as knowledge

        knowledge.rebuild_index = self._original_rebuild
        super().tearDown()

    def test_typed_material_is_saved_with_its_provenance(self):
        item = add_text_document(
            self.settings,
            "The CSE322 presentation is scheduled for 9 March 2026 in Room 402, "
            "and the submission deadline is 12 March 2026.",
            title="CSE322 presentation schedule",
            source="the department notice",
            supplied_by="Soron",
        )

        self.assertTrue(item.path.exists())
        self.assertEqual(item.authority, AUTHORITY_SUPPLIED)
        self.assertIn("9 March 2026", item.path.read_text(encoding="utf-8"))

    def test_typed_material_triggers_a_rebuild(self):
        add_text_document(
            self.settings,
            "The CSE322 presentation is scheduled for 9 March 2026 in Room 402, "
            "and the submission deadline is 12 March 2026.",
            title="CSE322 presentation schedule",
        )

        self.assertTrue(
            self._rebuilds,
            "the browser door saved the material but never rebuilt the index",
        )

    def test_typed_material_needs_something_to_save(self):
        with self.assertRaises(ValueError):
            add_text_document(self.settings, "   ")
        with self.assertRaises(ValueError):
            add_text_document(self.settings, "too short")


class TestCorrections(KnowledgeTestCase):
    def test_a_correction_is_written_with_its_provenance(self):
        item = add_correction(
            self.settings,
            question="What is the CSE laboratory registration code?",
            correct_answer="The code is CSE-LAB-441.",
            source="the notice on the lab door",
            wrong_answer="The code is CSE-LAB-999.",
            supplied_by="Soron",
        )

        text = item.path.read_text(encoding="utf-8")

        self.assertEqual(item.authority, AUTHORITY_CORRECTION)
        self.assertIn("CSE-LAB-441", text)
        self.assertIn("CSE-LAB-999", text)
        self.assertIn("the notice on the lab door", text)
        self.assertIn("Soron", text)
        self.assertIn("not an official document", text)

    def test_a_correction_needs_a_question_and_an_answer(self):
        with self.assertRaises(ValueError):
            add_correction(self.settings, question="", correct_answer="something")
        with self.assertRaises(ValueError):
            add_correction(self.settings, question="something", correct_answer="")

    def test_the_correction_becomes_retrievable(self):
        """The loop: refused before the correction, answered after it."""

        assistant, _ = self._assistant()

        before = assistant.ask("What is the CSE laboratory registration code?")
        self.assertTrue(before.refused)

        add_correction(
            self.settings,
            question="What is the CSE laboratory registration code?",
            correct_answer="The CSE laboratory registration code is CSE-LAB-441.",
            source="the notice on the lab door",
            supplied_by="Soron",
        )
        self._reindex()

        assistant, _ = self._assistant()
        after = assistant.ask("What is the CSE laboratory registration code?")

        self.assertFalse(after.refused, after.refusal_reason)
        self.assertIn("CSE-LAB-441", after.text)

    def test_the_citation_says_where_the_answer_came_from(self):
        """A student's correction must not be passed off as official."""

        add_correction(
            self.settings,
            question="What is the CSE laboratory registration code?",
            correct_answer="The CSE laboratory registration code is CSE-LAB-441.",
            source="the notice on the lab door",
            supplied_by="Soron",
        )
        self._reindex()

        assistant, _ = self._assistant()
        answer = assistant.ask("What is the CSE laboratory registration code?")

        self.assertTrue(answer.sources)
        authorities = {str(source.get("authority", "")).lower() for source in answer.sources}
        self.assertTrue(
            "student correction" in authorities or "supplied" in authorities,
            f"expected a non-official authority, got {authorities}",
        )

    def test_the_summary_lists_what_was_taught(self):
        add_correction(
            self.settings,
            question="What is the CSE laboratory registration code?",
            correct_answer="CSE-LAB-441.",
            supplied_by="Soron",
        )
        source = self.root / "note.txt"
        source.write_text("Some notes.", encoding="utf-8")
        add_document(self.settings, source, title="A note")

        summary = knowledge_summary(self.settings)

        self.assertEqual(summary["count"], 2)
        self.assertEqual(summary["by_kind"]["correction"], 1)
        self.assertEqual(summary["by_kind"]["document"], 1)
        for item in summary["items"]:
            self.assertFalse(item["official"])
            self.assertIn(item["authority"], (AUTHORITY_SUPPLIED, AUTHORITY_CORRECTION))

    def test_nothing_taught_is_an_empty_list(self):
        self.assertEqual(list_knowledge(self.settings), [])
        self.assertEqual(knowledge_summary(self.settings)["count"], 0)


if __name__ == "__main__":
    unittest.main()
