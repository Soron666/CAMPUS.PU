"""CAMPUS.PU retrieval layer: BM25, dense vectors, hybrid fusion."""

from .bm25 import BM25Index
from .dense import (
    EmbeddingBackend,
    FastEmbedBackend,
    HashEmbeddingBackend,
    OllamaEmbeddingBackend,
    build_backend,
    ollama_available,
)
from .hybrid import HybridRetriever, SearchResult

__all__ = [
    "BM25Index",
    "EmbeddingBackend",
    "FastEmbedBackend",
    "HashEmbeddingBackend",
    "HybridRetriever",
    "OllamaEmbeddingBackend",
    "SearchResult",
    "build_backend",
    "ollama_available",
]
