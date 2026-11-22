"""Hybrid retrieval: BM25 + dense vectors, fused with Reciprocal Rank Fusion.

Why fusion rather than a weighted sum of raw scores
----------------------------------------------------
BM25 scores are unbounded and corpus-dependent; cosine similarity is bounded
in [-1, 1].  Adding them directly means the retriever's behaviour changes
whenever the corpus grows, and it makes the refusal threshold impossible to
calibrate.  Reciprocal Rank Fusion sidesteps both problems: it only needs
the *ordering* each retriever produces, so the two score scales never meet.

Fusion formula::

    RRF(d) = w_lex / (k + rank_lex(d)) + w_dense / (k + rank_dense(d))

Confidence, which is a separate quantity, is what the refusal gate reads.
It is a weighted blend of the two normalised scores and lives on a 0..1
scale, so a threshold on it means the same thing on every machine.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from ..config import Settings
from ..corpus.models import Chunk, SearchHit
from ..corpus.store import CorpusIndex
from ..textproc import content_tokens, is_bangla, tokenize
from .bm25 import BM25Index
from .dense import EmbeddingBackend, build_backend


@dataclass
class SearchResult:
    """Everything the answering layer needs to know about a retrieval."""

    query: str
    hits: list[SearchHit] = field(default_factory=list)
    confidence: float = 0.0
    lexical_confidence: float = 0.0
    dense_confidence: float = 0.0
    sufficient: bool = False
    reason: str = ""
    timings_ms: dict[str, float] = field(default_factory=dict)

    @property
    def best(self) -> SearchHit | None:
        return self.hits[0] if self.hits else None

    def to_dict(self) -> dict[str, Any]:
        return {
            "query": self.query,
            "confidence": round(self.confidence, 4),
            "lexical_confidence": round(self.lexical_confidence, 4),
            "dense_confidence": round(self.dense_confidence, 4),
            "sufficient": self.sufficient,
            "reason": self.reason,
            "timings_ms": {k: round(v, 2) for k, v in self.timings_ms.items()},
            "hits": [hit.to_dict() for hit in self.hits],
        }


class HybridRetriever:
    """The retrieval stage of CAMPUS.PU."""

    def __init__(
        self,
        index: CorpusIndex,
        settings: Settings,
        *,
        backend: EmbeddingBackend | None = None,
    ) -> None:
        self.index = index
        self.settings = settings
        self.backend = backend

        self.bm25 = BM25Index.build(
            [chunk.tokens for chunk in index.chunks],
            k1=settings.bm25_k1,
            b=settings.bm25_b,
        )

        self._matrix: np.ndarray | None = None
        if index.embeddings is not None and len(index.embeddings):
            matrix = np.asarray(index.embeddings, dtype=np.float32)
            if matrix.shape[0] == len(index.chunks):
                norms = np.linalg.norm(matrix, axis=1, keepdims=True)
                norms[norms == 0] = 1.0
                self._matrix = matrix / norms

    # -- dense ----------------------------------------------------------
    def _ensure_backend(self) -> EmbeddingBackend | None:
        if self._matrix is None:
            return None
        if self.backend is None:
            try:
                self.backend = build_backend(self.settings)
            except Exception:
                self.backend = None
        return self.backend

    def _dense_can_read(self, query: str, backend: object | None) -> bool:
        """Can the embedding model judge this query's script?

        The default model is ``BAAI/bge-small-en-v1.5`` -- an English model.
        Handed a Bangla sentence it returns a vector that means nothing,
        and that vector then competes for the fusion exactly like a real
        one.  The multilingual model on the 16 GB tier can read both, and
        for it this returns True.
        """

        if not is_bangla(query):
            return True
        model = str(getattr(backend, "model", "") or self.settings.embedding_model or "").lower()
        if not model:
            return True
        return not ("-en" in model or "english" in model)

    # -- search ---------------------------------------------------------
    def search(
        self,
        query: str,
        top_k: int | None = None,
        *,
        gate_query: str | None = None,
        min_coverage: float | None = None,
    ) -> SearchResult:
        """Retrieve evidence for ``query`` and decide whether it is enough.

        ``gate_query`` is the question the *gate* should judge, when it is
        not the one that was retrieved for.  It exists for follow-up
        questions: the retrieval query may be widened with the subject of
        the previous turn, but the student is still asking about the
        words in front of them, and widening the search must not make the
        gate more forgiving about those words.

        ``min_coverage`` overrides the share of the question's content
        words the evidence must contain.  It is used by the widened
        search only, where a slightly stricter bar is worth paying for.
        """

        top_k = top_k or self.settings.top_k_final
        started = time.perf_counter()

        tokens = tokenize(query)
        content = content_tokens(gate_query if gate_query is not None else query)

        # --- lexical ---
        bm25_scores = self.bm25.score(tokens)
        max_lexical = float(bm25_scores.max()) if bm25_scores.size else 0.0
        lexical_norm = bm25_scores / max_lexical if max_lexical > 0 else bm25_scores

        lexical_top = np.argsort(-lexical_norm)[: self.settings.top_k_lexical]
        lexical_rank: dict[int, int] = {}
        for position, doc_index in enumerate(lexical_top):
            lexical_rank[int(doc_index)] = position + 1

        timings = {"bm25": (time.perf_counter() - started) * 1000}

        # --- dense ---
        dense_scores = np.zeros(len(self.index.chunks), dtype=np.float32)
        dense_rank: dict[int, int] = {}
        backend = self._ensure_backend()
        if backend is not None and self._matrix is not None and self._matrix.size:
            dense_started = time.perf_counter()
            query_vector = backend.embed_one(query).reshape(1, -1)
            if query_vector.shape[1] == self._matrix.shape[1]:
                similarity = (self._matrix @ query_vector.T).reshape(-1)
                dense_scores = np.clip(similarity, 0.0, 1.0)
                order = np.argsort(-dense_scores)[: self.settings.top_k_dense]
                for position, doc_index in enumerate(order):
                    if dense_scores[doc_index] > 0:
                        dense_rank[int(doc_index)] = position + 1
            timings["dense"] = (time.perf_counter() - dense_started) * 1000

        # --- fusion ---
        k = self.settings.rrf_k
        w_lex = self.settings.lexical_weight
        w_dense = self.settings.dense_weight

        # A channel that cannot read the script gets no vote.  The default
        # embedding model is English-only, so for a Bangla query it returns
        # a vector that means nothing -- and it was out-voting a perfect
        # lexical match: the notice pages won the fusion on dense noise
        # while the one passage that actually held the answer lost.  When
        # the model cannot read the query, the lexical channel carries the
        # whole weight.
        dense_usable = self._dense_can_read(query, backend)
        if not dense_usable:
            w_lex, w_dense = 1.0, 0.0

        candidates = set(lexical_rank) | set(dense_rank)
        scored: list[tuple[float, int]] = []
        for doc_index in candidates:
            fused = 0.0
            if doc_index in lexical_rank:
                fused += w_lex / (k + lexical_rank[doc_index])
            if doc_index in dense_rank:
                fused += w_dense / (k + dense_rank[doc_index])
            scored.append((fused, doc_index))

        scored.sort(key=lambda item: item[0], reverse=True)

        hits: list[SearchHit] = []
        for rank, (fused, doc_index) in enumerate(scored[:top_k], start=1):
            chunk = self.index.chunks[doc_index]
            hits.append(
                SearchHit(
                    chunk=chunk,
                    score=float(fused),
                    lexical_score=float(lexical_norm[doc_index]),
                    dense_score=float(dense_scores[doc_index]),
                    rank=rank,
                )
            )

        # --- confidence and the refusal gate ---
        lexical_confidence = float(lexical_norm.max()) if lexical_norm.size else 0.0
        dense_confidence = float(dense_scores.max()) if dense_scores.size else 0.0
        best_hit = hits[0] if hits else None
        if best_hit is not None:
            confidence = (
                w_lex * best_hit.lexical_score + w_dense * best_hit.dense_score
            )
        else:
            confidence = 0.0

        sufficient, reason = self._judge(
            confidence=confidence,
            lexical_confidence=lexical_confidence,
            dense_confidence=dense_confidence,
            content=content,
            hits=hits,
            min_coverage=min_coverage,
        )

        timings["total"] = (time.perf_counter() - started) * 1000

        return SearchResult(
            query=query,
            hits=hits,
            confidence=confidence,
            lexical_confidence=lexical_confidence,
            dense_confidence=dense_confidence,
            sufficient=sufficient,
            reason=reason,
            timings_ms=timings,
        )

    def _judge(
        self,
        *,
        confidence: float,
        lexical_confidence: float,
        dense_confidence: float,
        content: list[str],
        hits: list[SearchHit],
        min_coverage: float | None = None,
    ) -> tuple[bool, str]:
        """Decide whether the retrieved evidence supports an answer.

        Three independent conditions must hold.  Requiring all three is
        deliberately strict: the cost of a wrong answer to a student
        ("the credit is 4.5" when the corpus says 3.0) is much higher than
        the cost of an unnecessary refusal.
        """

        if not hits:
            return False, "The corpus is empty, so there is nothing to ground an answer in."

        if confidence < self.settings.refuse_threshold:
            return False, (
                f"The best supporting passage scored {confidence:.2f}, below the "
                f"{self.settings.refuse_threshold:.2f} grounding threshold."
            )

        if lexical_confidence < self.settings.refuse_min_lexical:
            return False, (
                "No passage in the corpus shares the key terms of the question, "
                "so any answer would be a guess."
            )

        # Every content word of the question must appear somewhere in the
        # evidence, or at least most of them must.  A question about the
        # "exam fee" is not answered by a passage that never mentions fees.
        required = (
            self.settings.refuse_min_coverage if min_coverage is None else min_coverage
        )
        evidence_text = " ".join(hit.chunk.text.lower() for hit in hits[: self.settings.top_k_final])
        evidence_tokens = set(tokenize(evidence_text))
        if content:
            covered = sum(1 for token in set(content) if token in evidence_tokens)
            ratio = covered / len(set(content))
            if ratio < required:
                missing = sorted({t for t in set(content) if t not in evidence_tokens})[:6]
                return False, (
                    "The corpus passages do not cover the key terms of the "
                    f"question ({', '.join(missing)})."
                )

        return True, "The corpus contains passages that support an answer."

    # -- debugging ------------------------------------------------------
    def explain(self, query: str, doc_index: int) -> dict[str, Any]:
        """Per-term BM25 breakdown for one chunk -- used by the CLI."""

        tokens = tokenize(query)
        return {
            "chunk_id": self.index.chunks[doc_index].chunk_id
            if doc_index < len(self.index.chunks)
            else "",
            "terms": self.bm25.explain(tokens, doc_index),
        }

    def stats(self) -> dict[str, Any]:
        return {
            "chunks": len(self.index.chunks),
            "documents": len(self.index.documents),
            "vocabulary": len(self.bm25.postings),
            "avg_chunk_tokens": round(self.bm25.avgdl, 1),
            "has_dense_vectors": self._matrix is not None,
            "embedding_backend": self.backend.name if self.backend else "none",
        }
