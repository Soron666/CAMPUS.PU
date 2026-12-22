"""The on-disk corpus index.

Layout under ``index/``::

    documents.json   document metadata
    chunks.jsonl     one chunk per line
    embeddings.npy   dense vectors, float32, row-aligned with chunks.jsonl
    manifest.json    build stamp: counts, backend, model, dimension

The index is a plain set of files rather than a database so that a student
can copy it, inspect it, and understand it.  Nothing here requires a
server.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

import numpy as np

from ..config import Settings
from ..util import now_iso, read_json, read_jsonl, write_json, write_jsonl
from .models import Chunk, Document

DOCUMENTS_FILE = "documents.json"
CHUNKS_FILE = "chunks.jsonl"
EMBEDDINGS_FILE = "embeddings.npy"
MANIFEST_FILE = "manifest.json"


@dataclass
class CorpusIndex:
    """An in-memory corpus index ready for retrieval."""

    documents: list[Document]
    chunks: list[Chunk]
    embeddings: np.ndarray | None
    manifest: dict[str, Any]

    @property
    def empty(self) -> bool:
        return not self.chunks

    def chunk_by_id(self, chunk_id: str) -> Chunk | None:
        for chunk in self.chunks:
            if chunk.chunk_id == chunk_id:
                return chunk
        return None

    def document_by_id(self, doc_id: str) -> Document | None:
        for document in self.documents:
            if document.doc_id == doc_id:
                return document
        return None

    def summary(self) -> dict[str, Any]:
        return {
            "documents": len(self.documents),
            "chunks": len(self.chunks),
            "embeddings": 0 if self.embeddings is None else int(self.embeddings.shape[0]),
            "embedding_dim": 0 if self.embeddings is None else int(self.embeddings.shape[1]),
            "authority": self.manifest.get("authority", {}),
            "built_at": self.manifest.get("built_at", ""),
            "embedding_backend": self.manifest.get("embedding_backend", "none"),
            "embedding_model": self.manifest.get("embedding_model", ""),
        }


class IndexStore:
    """Reads and writes the index directory."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.dir = Path(settings.index_dir)

    # -- writing --------------------------------------------------------
    def save(
        self,
        documents: Iterable[Document],
        chunks: Iterable[Chunk],
        embeddings: np.ndarray | None,
        *,
        embedding_backend: str = "none",
        embedding_model: str = "",
        extra: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        self.dir.mkdir(parents=True, exist_ok=True)

        document_list = list(documents)
        chunk_list = list(chunks)

        write_json(self.dir / DOCUMENTS_FILE, [d.to_dict() for d in document_list])
        write_jsonl(self.dir / CHUNKS_FILE, (c.to_dict() for c in chunk_list))

        if embeddings is not None:
            matrix = np.asarray(embeddings, dtype=np.float32)
            if matrix.shape[0] != len(chunk_list):
                raise ValueError(
                    f"embedding rows ({matrix.shape[0]}) do not match chunks ({len(chunk_list)})"
                )
            np.save(self.dir / EMBEDDINGS_FILE, matrix)
        else:
            target = self.dir / EMBEDDINGS_FILE
            if target.exists():
                target.unlink()

        authority: dict[str, int] = {}
        for document in document_list:
            authority[document.authority] = authority.get(document.authority, 0) + 1

        manifest = {
            "built_at": now_iso(),
            "documents": len(document_list),
            "chunks": len(chunk_list),
            "embedding_backend": embedding_backend,
            "embedding_model": embedding_model,
            "embedding_dim": 0 if embeddings is None else int(np.asarray(embeddings).shape[1]),
            "authority": authority,
        }
        if extra:
            manifest.update(extra)
        write_json(self.dir / MANIFEST_FILE, manifest)
        return manifest

    # -- reading --------------------------------------------------------
    def load(self) -> CorpusIndex:
        documents = [Document.from_dict(d) for d in read_json(self.dir / DOCUMENTS_FILE, []) or []]
        # **A half-written file is not an empty one.**  The index is a
        # JSON-lines file, and a reader that stopped halfway through a
        # write -- the machine sleeping, the process killed -- leaves a
        # file that still opens but does not decode.  Reading one used to
        # raise a UnicodeDecodeError out of /health, which took the whole
        # service down with it: a corpus that cannot be decoded is a
        # corpus that is not there, and the honest answer is the no-index
        # one rather than a 500.
        try:
            chunks = [Chunk.from_dict(c) for c in read_jsonl(self.dir / CHUNKS_FILE)]
        except (UnicodeDecodeError, OSError, ValueError):
            chunks = []
        manifest = read_json(self.dir / MANIFEST_FILE, {}) or {}

        embeddings: np.ndarray | None = None
        vector_file = self.dir / EMBEDDINGS_FILE
        if vector_file.exists():
            try:
                embeddings = np.load(vector_file)
            except (ValueError, OSError):
                embeddings = None

        return CorpusIndex(
            documents=documents,
            chunks=chunks,
            embeddings=embeddings,
            manifest=manifest,
        )

    def exists(self) -> bool:
        return (self.dir / CHUNKS_FILE).exists()
