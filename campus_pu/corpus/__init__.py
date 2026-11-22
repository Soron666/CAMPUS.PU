"""CAMPUS.PU corpus layer: load, chunk, index."""

from .chunker import chunk_document
from .loaders import load_document
from .models import Chunk, Document, SearchHit
from .pipeline import BuildResult, build_corpus, discover_documents
from .store import CorpusIndex, IndexStore

__all__ = [
    "BuildResult",
    "Chunk",
    "CorpusIndex",
    "Document",
    "IndexStore",
    "SearchHit",
    "build_corpus",
    "chunk_document",
    "discover_documents",
    "load_document",
]
