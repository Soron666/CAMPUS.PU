"""BM25, implemented from scratch.

The project needs a lexical retriever that is transparent: the report has
to be able to say exactly why a chunk was retrieved and what the scoring
formula was.  A third-party BM25 would hide the term-frequency saturation
and length normalisation behind a black box, so this is a direct
implementation of the Robertson/Sparck-Jones formulation.

For query terms ``t`` in ``q`` and document ``d``::

    score(d, q) = sum_t  IDF(t) * ( f(t,d) * (k1 + 1) )
                             ---------------------------------
                             f(t,d) + k1 * (1 - b + b * |d| / avgdl)

    IDF(t)     = log(1 + (N - df(t) + 0.5) / (df(t) + 0.5))

``k1`` controls how quickly repeated terms stop helping (default 1.5) and
``b`` controls how strongly long chunks are penalised (default 0.75).

The implementation uses an inverted index so a query touches only the
postings of its own terms, which keeps a query over a few thousand chunks
in the low milliseconds.
"""

from __future__ import annotations

import math
from collections import Counter
from dataclasses import dataclass, field

import numpy as np


@dataclass
class BM25Index:
    """An inverted index over tokenised chunks."""

    k1: float = 1.5
    b: float = 0.75
    postings: dict[str, list[tuple[int, int]]] = field(default_factory=dict)
    doc_len: np.ndarray = field(default_factory=lambda: np.zeros(0, dtype=np.float32))
    avgdl: float = 0.0
    n_docs: int = 0

    # -- building -------------------------------------------------------
    @classmethod
    def build(cls, documents: list[list[str]], *, k1: float = 1.5, b: float = 0.75) -> "BM25Index":
        index = cls(k1=k1, b=b)
        lengths = np.zeros(len(documents), dtype=np.float32)

        term_docs: dict[str, list[tuple[int, int]]] = {}
        for doc_index, tokens in enumerate(documents):
            counts = Counter(tokens)
            lengths[doc_index] = len(tokens)
            for term, freq in counts.items():
                term_docs.setdefault(term, []).append((doc_index, freq))

        index.postings = term_docs
        index.doc_len = lengths
        index.n_docs = len(documents)
        index.avgdl = float(lengths.mean()) if len(lengths) else 0.0
        return index

    # -- scoring --------------------------------------------------------
    def idf(self, term: str) -> float:
        df = len(self.postings.get(term, ()))
        if df == 0:
            return 0.0
        return math.log(1.0 + (self.n_docs - df + 0.5) / (df + 0.5))

    def score(self, query_tokens: list[str]) -> np.ndarray:
        """Return a score per document (0.0 where the term does not occur)."""

        scores = np.zeros(self.n_docs, dtype=np.float32)
        if not self.n_docs:
            return scores

        query_counts = Counter(query_tokens)
        for term, qtf in query_counts.items():
            posting = self.postings.get(term)
            if not posting:
                continue
            idf = self.idf(term)
            if idf <= 0.0:
                continue
            # Saturated query-term frequency: a term repeated three times
            # in the question is strong evidence but not three times
            # stronger than one.
            q_weight = (qtf * 3.0) / (qtf + 2.0)

            for doc_index, freq in posting:
                norm = 1.0 - self.b + self.b * (
                    self.doc_len[doc_index] / self.avgdl if self.avgdl else 1.0
                )
                denominator = freq + self.k1 * norm
                if denominator <= 0:
                    continue
                scores[doc_index] += idf * q_weight * (freq * (self.k1 + 1.0)) / denominator

        return scores

    def explain(self, query_tokens: list[str], doc_index: int, limit: int = 8) -> list[dict]:
        """Per-term contribution of the query terms to one document's score."""

        contributions: list[dict] = []
        for term in dict.fromkeys(query_tokens):
            posting = self.postings.get(term)
            if not posting:
                continue
            freq = 0
            for doc, tf in posting:
                if doc == doc_index:
                    freq = tf
                    break
            if not freq:
                continue
            idf = self.idf(term)
            norm = 1.0 - self.b + self.b * (
                self.doc_len[doc_index] / self.avgdl if self.avgdl else 1.0
            )
            denominator = freq + self.k1 * norm
            contribution = idf * (freq * (self.k1 + 1.0)) / denominator if denominator else 0.0
            contributions.append(
                {
                    "term": term,
                    "tf": freq,
                    "idf": round(idf, 4),
                    "contribution": round(float(contribution), 4),
                }
            )
        contributions.sort(key=lambda item: item["contribution"], reverse=True)
        return contributions[:limit]
