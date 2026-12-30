"""Hybrid retrieval: fusion, confidence and the refusal gate."""

from __future__ import annotations

import unittest

import numpy as np

from campus_pu.config import Settings
from campus_pu.corpus.models import Chunk, Document
from campus_pu.corpus.store import CorpusIndex
from campus_pu.retrieval.dense import HashEmbeddingBackend
from campus_pu.retrieval.hybrid import HybridRetriever, _official_acronym_aliases
from campus_pu.textproc import content_tokens, stem


def build_corpus() -> CorpusIndex:
    specs = [
        (
            "doc-hostel",
            "Hostel Allocation Notice",
            "Hostel allocation for the new session opens on 10 February. "
            "Students must apply through the student portal. The allotted "
            "room number is published on the notice board.",
        ),
        (
            "doc-fees",
            "Tuition Fee Schedule",
            "The tuition fee for the BSc in CSE is 3,500 BDT per credit for the "
            "Spring 2025 semester. Payment must be made before registration.",
        ),
        (
            "doc-calendar",
            "Academic Calendar",
            "The examination for the Spring 2025 semester begins on 22 February "
            "and the semester registration closes on 15 January.",
        ),
        (
            "doc-library",
            "Library Handbook",
            "The library opens at nine in the morning and closes at eight in "
            "the evening. The reading room is on the third floor.",
        ),
    ]

    chunks: list[Chunk] = []
    documents: list[Document] = []
    for doc_id, title, text in specs:
        documents.append(Document(doc_id=doc_id, title=title, path=doc_id, page_count=4))
        chunks.append(
            Chunk(
                chunk_id=f"{doc_id}#0000",
                doc_id=doc_id,
                title=title,
                text=text,
                ordinal=0,
                page=1,
                tokens=content_tokens(text),
            )
        )

    return CorpusIndex(documents=documents, chunks=chunks, embeddings=None, manifest={})


class TestHybridRetriever(unittest.TestCase):
    def setUp(self):
        self.settings = Settings.from_env()
        self.settings.refuse_threshold = 0.05
        self.settings.refuse_min_lexical = 0.02
        self.index = build_corpus()
        self.retriever = HybridRetriever(self.index, self.settings)

    def test_acronyms_are_expanded_only_from_official_definitions(self):
        definition = "The Department of Computer Science and Engineering (CSE) teaches students."
        official = Chunk(
            chunk_id="official#0",
            doc_id="official",
            title="CSE Department",
            text=definition,
            authority="official",
        )
        supplied = Chunk(
            chunk_id="supplied#0",
            doc_id="supplied",
            title="Student note",
            text=definition,
            authority="supplied",
        )
        expected = tuple(stem(word) for word in ("Computer", "Science", "Engineering"))
        self.assertEqual(_official_acronym_aliases([official]).get("cse"), expected)
        self.assertNotIn("cse", _official_acronym_aliases([supplied]))

    def test_finds_the_right_document(self):
        result = self.retriever.search("When does the hostel allocation open?")
        self.assertTrue(result.hits)
        self.assertEqual(result.hits[0].chunk.doc_id, "doc-hostel")

    def test_finds_the_fee(self):
        result = self.retriever.search("What is the tuition fee for the CSE programme?")
        self.assertEqual(result.hits[0].chunk.doc_id, "doc-fees")

    def test_confidence_is_bounded(self):
        result = self.retriever.search("tuition fee")
        self.assertGreaterEqual(result.confidence, 0.0)
        self.assertLessEqual(result.confidence, 1.0)

    def test_off_topic_question_is_refused(self):
        result = self.retriever.search("Who won the Bangladesh Premier League?")
        self.assertFalse(result.sufficient)
        self.assertTrue(result.reason)

    def test_high_threshold_refuses_everything(self):
        self.settings.refuse_threshold = 0.99
        result = self.retriever.search("tuition fee")
        self.assertFalse(result.sufficient)

    def test_empty_corpus_refuses(self):
        empty = CorpusIndex(documents=[], chunks=[], embeddings=None, manifest={})
        retriever = HybridRetriever(empty, self.settings)
        result = retriever.search("anything")
        self.assertFalse(result.sufficient)
        self.assertEqual(result.hits, [])

    def test_dense_backend_is_used_when_vectors_exist(self):
        backend = HashEmbeddingBackend(dim=64)
        vectors = backend.embed([chunk.text for chunk in self.index.chunks])
        index = CorpusIndex(
            documents=self.index.documents,
            chunks=self.index.chunks,
            embeddings=vectors,
            manifest={},
        )
        retriever = HybridRetriever(index, self.settings, backend=backend)
        result = retriever.search("hostel allocation")
        self.assertTrue(result.hits)
        self.assertGreater(result.dense_confidence, 0.0)
        self.assertEqual(retriever.stats()["has_dense_vectors"], True)

    def test_rrf_ordering_is_stable(self):
        first = [hit.chunk.chunk_id for hit in self.retriever.search("semester registration").hits]
        second = [hit.chunk.chunk_id for hit in self.retriever.search("semester registration").hits]
        self.assertEqual(first, second)

    def test_top_k_is_respected(self):
        result = self.retriever.search("the", top_k=2)
        self.assertLessEqual(len(result.hits), 2)

    def test_explain_reports_contributions(self):
        result = self.retriever.search("tuition fee")
        top = result.hits[0].chunk
        doc_index = next(
            (i for i, c in enumerate(self.index.chunks) if c.chunk_id == top.chunk_id), 0
        )
        explanation = self.retriever.explain("tuition fee", doc_index)
        self.assertTrue(explanation["terms"])
        self.assertIn("tuition", [item["term"] for item in explanation["terms"]])

    def test_search_result_serialises(self):
        payload = self.retriever.search("tuition fee").to_dict()
        self.assertIn("hits", payload)
        self.assertIn("confidence", payload)


class TestHashEmbedding(unittest.TestCase):
    def test_deterministic(self):
        backend = HashEmbeddingBackend(dim=64)
        a = backend.embed(["hello world"])
        b = backend.embed(["hello world"])
        np.testing.assert_allclose(a, b)

    def test_normalised(self):
        backend = HashEmbeddingBackend(dim=64)
        vector = backend.embed(["hostel allocation notice"])
        self.assertAlmostEqual(float(np.linalg.norm(vector)), 1.0, places=4)

    def test_similar_text_closer_than_unrelated(self):
        backend = HashEmbeddingBackend(dim=256)
        a = backend.embed_one("hostel allocation notice")
        b = backend.embed_one("hostel allocation form")
        c = backend.embed_one("tuition fee payment schedule")
        self.assertGreater(float(a @ b), float(a @ c))

    def test_empty_input(self):
        backend = HashEmbeddingBackend(dim=32)
        self.assertEqual(backend.embed([]).shape, (0, 32))


class TestScriptAwareDenseChannel(unittest.TestCase):
    """A channel that cannot read the script gets no vote."""

    def setUp(self):
        self.retriever = HybridRetriever(build_corpus(), Settings.from_env())

    def test_an_english_model_cannot_judge_a_bangla_query(self):
        backend = type("B", (), {"model": "BAAI/bge-small-en-v1.5"})()
        self.assertFalse(
            self.retriever._dense_can_read("প্রেসিডেন্সি ইউনিভার্সিটিতে কোন সালে?", backend)
        )

    def test_a_multilingual_model_can(self):
        backend = type(
            "B", (), {"model": "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"}
        )()
        self.assertTrue(
            self.retriever._dense_can_read("প্রেসিডেন্সি ইউনিভার্সিটিতে কোন সালে?", backend)
        )

    def test_an_english_query_is_always_readable(self):
        backend = type("B", (), {"model": "BAAI/bge-small-en-v1.5"})()
        self.assertTrue(self.retriever._dense_can_read("How many faculty members?", backend))


if __name__ == "__main__":
    unittest.main()
