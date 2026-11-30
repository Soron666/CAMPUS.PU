"""CAMPUS.PU retrieval layer: BM25, dense vectors, hybrid fusion."""

from .bm25 import BM25Index
from .dense import (
    EmbeddingBackend,
    FastEmbedBackend,
    HashEmbeddingBackend,
    build_backend,
)
from .hybrid import HybridRetriever, SearchResult

__all__ = [
    "BM25Index",
    "EmbeddingBackend",
    "FastEmbedBackend",
    "HashEmbeddingBackend",
    "HybridRetriever",
    "SearchResult",
    "build_backend",
]
