"""The dense half of the retrieval only runs on a machine that can speak
its language.

The index stores the name of the embedding model it was built with, and
the vectors in it are only comparable with vectors from that same model.
A machine that can only produce hash vectors cannot compare them with the
fastembed vectors in the shipped index -- and nothing downstream can tell,
because the cosine of two unrelated vectors is still a number.  The
widths are deliberately the same, so a shape check does not catch it.

The fix is to refuse the comparison: the dense half is switched off, the
reason is recorded, and the doctor and the status command say so out
loud.  The alternative -- feeding noise into the rank fusion -- was
measured on the shipped index, and it cost 13 points of retrieval hit
rate (0.925 down to 0.792) and let three questions through the grounding
gate with answers that did not contain the answer.
"""

from __future__ import annotations

import unittest

import numpy as np

from campus_pu.config import Settings
from campus_pu.corpus.models import Chunk, Document
from campus_pu.corpus.store import CorpusIndex
from campus_pu.retrieval.dense import HashEmbeddingBackend
from campus_pu.retrieval.hybrid import HybridRetriever
from campus_pu.textproc import content_tokens


def make_index(manifest: dict, embeddings: np.ndarray | None = None) -> CorpusIndex:
    body = (
        "The tuition fee for the CSE322 course is 3,500 BDT. "
        "Registration for the Spring 2025 semester closes on 15 January."
    )
    chunk = Chunk(
        chunk_id="doc-1#0000",
        doc_id="doc-1",
        title="Academic Calendar",
        text=body,
        ordinal=0,
        page=4,
        section="Fees",
        tokens=content_tokens(body),
    )
    document = Document(doc_id="doc-1", title="Academic Calendar", path="x", page_count=10)
    return CorpusIndex(
        documents=[document],
        chunks=[chunk],
        embeddings=embeddings,
        manifest=manifest,
    )


def make_retriever(manifest: dict, backend) -> HybridRetriever:
    settings = Settings.from_env()
    vector = np.zeros((1, 384), dtype=np.float32)
    vector[0][0] = 1.0
    index = make_index(manifest, vector)
    return HybridRetriever(index, settings, backend=backend)


class TestDenseBackendMatch(unittest.TestCase):
    def test_a_matching_backend_keeps_the_dense_half(self):
        retriever = make_retriever(
            {"embedding_backend": "hash", "embedding_model": "hash-384"},
            HashEmbeddingBackend(dim=384),
        )
        self.assertIsNotNone(retriever._ensure_backend())  # noqa: SLF001
        self.assertEqual(retriever.dense_disabled_reason, "")

    def test_a_different_backend_switches_the_dense_half_off(self):
        retriever = make_retriever(
            {
                "embedding_backend": "fastembed",
                "embedding_model": "BAAI/bge-small-en-v1.5",
            },
            HashEmbeddingBackend(dim=384),
        )
        self.assertIsNone(retriever._ensure_backend())  # noqa: SLF001
        self.assertIn("fastembed", retriever.dense_disabled_reason)

    def test_the_same_backend_with_a_different_model_is_also_a_mismatch(self):
        retriever = make_retriever(
            {"embedding_backend": "hash", "embedding_model": "hash-384"},
            _RenamedBackend("hash", "hash-512"),
        )
        self.assertIsNone(retriever._ensure_backend())  # noqa: SLF001

    def test_an_index_with_no_stamp_is_left_alone(self):
        """Nothing to compare against, so nothing is switched off."""

        retriever = make_retriever({}, HashEmbeddingBackend(dim=384))
        self.assertIsNotNone(retriever._ensure_backend())  # noqa: SLF001

    def test_a_failed_build_in_the_stamp_is_read_as_the_backend_name(self):
        """The stamp can read "fastembed (failed: RuntimeError)"."""

        retriever = make_retriever(
            {"embedding_backend": "fastembed (failed: RuntimeError)"},
            _RenamedBackend("fastembed", "BAAI/bge-small-en-v1.5"),
        )
        self.assertIsNotNone(retriever._ensure_backend())  # noqa: SLF001

    def test_the_search_still_works_without_the_dense_half(self):
        """Switching the dense half off must not switch the retrieval off."""

        retriever = make_retriever(
            {
                "embedding_backend": "fastembed",
                "embedding_model": "BAAI/bge-small-en-v1.5",
            },
            HashEmbeddingBackend(dim=384),
        )
        result = retriever.search("tuition fee CSE322", top_k=5)
        self.assertTrue(result.hits, "the lexical half must still find the passage")


class _RenamedBackend(HashEmbeddingBackend):
    """A backend that claims a different identity."""

    def __init__(self, name: str, model: str) -> None:
        super().__init__(dim=384)
        self.name = name
        self.model = model


class TestTheMismatchIsReported(unittest.TestCase):
    """The command line has to say it out loud."""

    def test_status_names_the_mismatch(self):
        from campus_pu.cli import _embedding_mismatch

        vector = np.zeros((1, 384), dtype=np.float32)
        vector[0][0] = 1.0
        index = make_index(
            {"embedding_backend": "fastembed", "embedding_model": "BAAI/bge-small-en-v1.5"},
            vector,
        )
        message = _embedding_mismatch(index, HashEmbeddingBackend(dim=384))
        self.assertIn("fastembed", message)
        self.assertIn("hash", message)

    def test_a_matching_pair_is_not_reported(self):
        from campus_pu.cli import _embedding_mismatch

        vector = np.zeros((1, 384), dtype=np.float32)
        vector[0][0] = 1.0
        index = make_index(
            {"embedding_backend": "hash", "embedding_model": "hash-384"}, vector
        )
        self.assertEqual(_embedding_mismatch(index, HashEmbeddingBackend(dim=384)), "")

    def test_an_index_without_vectors_is_not_reported(self):
        from campus_pu.cli import _embedding_mismatch

        index = make_index(
            {"embedding_backend": "fastembed", "embedding_model": "BAAI/bge-small-en-v1.5"},
            embeddings=None,
        )
        self.assertEqual(_embedding_mismatch(index, HashEmbeddingBackend(dim=384)), "")


if __name__ == "__main__":
    unittest.main()
