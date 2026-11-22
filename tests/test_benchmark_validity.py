"""The shipped benchmark must stay answerable from the corpus.

This is the guard that keeps the measurement honest.  Every answerable
question has to name a fact the corpus actually states, in a document the
retriever is scored against.  If somebody adds a question the corpus cannot
answer, or points a question at the wrong page, this test fails instead of
the evaluation quietly reporting a number that means nothing.

The unanswerable half is checked by the coverage sweep, which is a
retrieval-level judgement and needs the evidence read; here we assert the
mechanical part that can be asserted automatically.
"""

from __future__ import annotations

import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from campus_pu.config import Settings
from campus_pu.corpus.store import IndexStore
from campus_pu.eval.benchmark import load_benchmark


def _load_validator():
    """Import the validator script, which lives in scripts/ rather than the package."""

    path = ROOT / "scripts" / "validate_benchmark.py"
    spec = importlib.util.spec_from_file_location("validate_benchmark", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


class TestShippedBenchmarkIsValid(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        settings = Settings.from_env()
        cls.index = IndexStore(settings).load()
        if not cls.index.chunks:
            raise unittest.SkipTest("no corpus index built; run `python -m campus_pu ingest` first")
        cls.questions = load_benchmark(ROOT / "benchmark" / "questions.json")

    def test_benchmark_shape(self):
        answerable = [q for q in self.questions if q.answerable]
        unanswerable = [q for q in self.questions if not q.answerable]
        self.assertEqual(len(answerable), 120)
        self.assertEqual(len(unanswerable), 40)

    def test_every_answerable_question_names_its_documents(self):
        for question in self.questions:
            if not question.answerable:
                continue
            self.assertTrue(
                question.expected_keywords,
                f"{question.id} has no expected keywords, so it cannot be scored",
            )
            self.assertTrue(
                question.expected_documents,
                f"{question.id} has no expected documents, so retrieval cannot be scored",
            )

    def test_no_expected_keyword_is_absent_from_the_corpus(self):
        validator = _load_validator()
        corpus_text = validator.normalize(" ".join(c.text for c in self.index.chunks))
        for question in self.questions:
            if not question.answerable:
                continue
            for keyword in question.expected_keywords:
                self.assertTrue(
                    validator.keyword_present(keyword, corpus_text),
                    f"{question.id}: expected keyword {keyword!r} is not in the corpus",
                )

    def test_every_expected_keyword_is_in_an_expected_document(self):
        validator = _load_validator()
        doc_text: dict[str, str] = {}
        for chunk in self.index.chunks:
            header = f" {chunk.title} {chunk.section or ''} "
            doc_text[chunk.doc_id] = doc_text.get(chunk.doc_id, "") + header + chunk.text
        title_to_docs: dict[str, list[str]] = {}
        for doc in self.index.documents:
            title_to_docs.setdefault(doc.title, []).append(doc.doc_id)

        for question in self.questions:
            if not question.answerable:
                continue
            target_ids: list[str] = []
            for title in question.expected_documents:
                target_ids.extend(title_to_docs.get(title, []))
            self.assertTrue(
                target_ids,
                f"{question.id}: expected documents {question.expected_documents} are not in the corpus",
            )
            haystack = validator.normalize(
                " ".join(doc_text.get(doc_id, "") for doc_id in target_ids)
            )
            for keyword in question.expected_keywords:
                self.assertTrue(
                    validator.keyword_present(keyword, haystack),
                    f"{question.id}: keyword {keyword!r} is not in {question.expected_documents}",
                )

    def test_declared_alternatives_are_admissible(self):
        validator = _load_validator()
        corpus_text = validator.normalize(" ".join(c.text for c in self.index.chunks))
        for question in self.questions:
            for canonical, variants in question.keyword_alternatives.items():
                self.assertIn(canonical, question.expected_keywords)
                for variant in variants:
                    self.assertTrue(
                        validator.variant_is_admissible(canonical, variant, corpus_text),
                        f"{question.id}: alternative {variant!r} for {canonical!r} is not admissible",
                    )


if __name__ == "__main__":
    unittest.main()
