"""Dense embeddings with swappable backends.

The same retrieval code has to run on three different machines:

    fastembed   ONNX sentence-transformers, runs fully offline after the
                one-time model download.  This is the default, because it
                needs no GPU and no local model server.
    ollama      whatever embedding model the student already has pulled.
    hash        a deterministic, dependency-free fallback.  It is not
                semantic -- it is a hashing trick over character n-grams --
                but it keeps the whole pipeline runnable and testable
                where no model can be downloaded.

Every backend returns L2-normalised float32 rows, so cosine similarity is
a plain dot product everywhere downstream.
"""

from __future__ import annotations

import hashlib
import os
from abc import ABC, abstractmethod
from pathlib import Path

import numpy as np

from ..config import Settings
from ..textproc import content_tokens

DEFAULT_FASTEMBED_MODEL = "BAAI/bge-small-en-v1.5"

# The 16 GB tier model.  Multilingual, so Bangla questions and Bangla
# notices are handled properly.
MULTILINGUAL_MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"


class EmbeddingBackend(ABC):
    """Common interface for every embedding backend."""

    name: str = "base"
    model: str = ""
    dim: int = 384

    @abstractmethod
    def embed(self, texts: list[str]) -> np.ndarray:
        """Return an (n, dim) float32 array of normalised vectors."""

    def embed_one(self, text: str) -> np.ndarray:
        return self.embed([text])[0]

    def info(self) -> dict:
        return {"backend": self.name, "model": self.model, "dim": self.dim}


class FastEmbedBackend(EmbeddingBackend):
    """ONNX sentence-transformers through the fastembed package."""

    name = "fastembed"

    def __init__(self, model: str = DEFAULT_FASTEMBED_MODEL, cache_dir: Path | None = None) -> None:
        from fastembed import TextEmbedding  # imported lazily

        self.model = model
        self._embedder = TextEmbedding(
            model_name=model,
            cache_dir=str(cache_dir) if cache_dir else None,
        )
        self.dim = int(self._embedder.dim if hasattr(self._embedder, "dim") else 384)

    def embed(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, self.dim), dtype=np.float32)
        vectors = np.asarray(list(self._embedder.embed(texts)), dtype=np.float32)
        return _normalize(vectors)


class OllamaEmbeddingBackend(EmbeddingBackend):
    """Embeddings from a local Ollama server."""

    name = "ollama"

    def __init__(self, model: str, host: str = "http://127.0.0.1:11434", dim: int = 768) -> None:
        self.model = model
        self.host = host.rstrip("/")
        self.dim = dim

    def embed(self, texts: list[str]) -> np.ndarray:
        import urllib.request

        if not texts:
            return np.zeros((0, self.dim), dtype=np.float32)
        rows: list[list[float]] = []
        for text in texts:
            payload = f'{{"model": "{self.model}", "prompt": {_json_escape(text)}}}'
            request = urllib.request.Request(
                f"{self.host}/api/embeddings",
                data=payload.encode("utf-8"),
                headers={"Content-Type": "application/json"},
            )
            with urllib.request.urlopen(request, timeout=120) as response:
                import json

                body = json.loads(response.read().decode("utf-8"))
            rows.append([float(x) for x in body.get("embedding", [])])

        if rows:
            self.dim = len(rows[0])
        return _normalize(np.asarray(rows, dtype=np.float32))


class HashEmbeddingBackend(EmbeddingBackend):
    """Deterministic hashing-trick embeddings -- no model, no network.

    This is not a semantic model.  It exists so that the retrieval and
    grounding code paths can be exercised end to end on a machine where no
    model can be downloaded, and so the test suite never needs the network.
    """

    name = "hash"

    def __init__(self, dim: int = 384) -> None:
        self.dim = dim
        self.model = f"hash-{dim}"

    def embed(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, self.dim), dtype=np.float32)
        rows = []
        for text in texts:
            vector = np.zeros(self.dim, dtype=np.float32)
            tokens = content_tokens(text) or content_tokens(text.lower())
            for token in tokens:
                digest = hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest()
                index = int.from_bytes(digest[:4], "little") % self.dim
                sign = 1.0 if digest[4] % 2 == 0 else -1.0
                vector[index] += sign
            # Character trigrams give the vector a little fuzzy matching
            # ability, so "registration" and "registering" land closer than
            # pure word hashing would put them.
            low = text.lower()
            for i in range(len(low) - 2):
                trigram = low[i : i + 3]
                digest = hashlib.blake2b(trigram.encode("utf-8"), digest_size=8).digest()
                index = int.from_bytes(digest[:4], "little") % self.dim
                sign = 1.0 if digest[4] % 2 == 0 else -1.0
                vector[index] += 0.35 * sign
            rows.append(vector)
        return _normalize(np.asarray(rows, dtype=np.float32))


def _normalize(matrix: np.ndarray) -> np.ndarray:
    if matrix.size == 0:
        return matrix.astype(np.float32)
    norms = np.linalg.norm(matrix, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    return (matrix / norms).astype(np.float32)


def _json_escape(text: str) -> str:
    import json

    return json.dumps(text)


# ----------------------------------------------------------------------
# Factory
# ----------------------------------------------------------------------

def ollama_available(host: str, timeout: float = 1.5) -> bool:
    """True when a local Ollama server answers on ``host``."""

    import urllib.error
    import urllib.request

    try:
        with urllib.request.urlopen(f"{host.rstrip('/')}/api/tags", timeout=timeout):
            return True
    except (urllib.error.URLError, OSError, ValueError):
        return False


class CachedEmbeddingBackend(EmbeddingBackend):
    """A backend that remembers the vectors it has already computed.

    Re-indexing after one new document arrives used to mean embedding every
    chunk again -- four minutes of CPU on a laptop.  That is long enough
    that a student who teaches the assistant something and asks about it
    straight away is told the corpus does not know, which is exactly the
    wrong answer to "I just taught you that".

    The cache is keyed by the text itself, so a chunk that has not changed
    keeps its vector, and a rebuild after a single correction only embeds
    the new passage.  It is keyed by backend and model as well, because
    the same text under a different model is a different vector.
    """

    def __init__(self, inner: EmbeddingBackend, cache_dir: Path) -> None:
        self.inner = inner
        self.name = inner.name
        self.model = inner.model
        self.dim = inner.dim
        self.path = Path(cache_dir) / f"embeddings-{inner.name}-{_slug(inner.model)}.npz"
        self._cache: dict[bytes, np.ndarray] = {}
        self._load()

    # -- the cache file ------------------------------------------------

    def _load(self) -> None:
        if not self.path.exists():
            return
        try:
            with np.load(self.path, allow_pickle=False) as data:
                keys = data["keys"]
                vectors = data["vectors"]
            if vectors.ndim != 2 or vectors.shape[0] != keys.shape[0]:
                return
            self._cache = {
                bytes(key): vectors[index] for index, key in enumerate(keys)
            }
            self.dim = int(vectors.shape[1])
        except Exception:  # noqa: BLE001 - a damaged cache is not a reason to stop
            self._cache = {}

    def _save(self) -> None:
        if not self._cache:
            return
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            keys = np.frombuffer(
                b"".join(self._cache.keys()), dtype=np.uint8
            ).reshape(len(self._cache), -1)
            vectors = np.asarray(list(self._cache.values()), dtype=np.float32)
            # The file is written through an explicit handle so that it is
            # closed before this returns.  A cache file that is still open
            # cannot be deleted, and the test suite deletes its temporary
            # directory at the end of every test.
            with open(self.path, "wb") as handle:
                np.savez(handle, keys=keys, vectors=vectors)
        except Exception:  # noqa: BLE001 - the cache is an optimisation, not a requirement
            pass

    # -- the backend ----------------------------------------------------

    def embed(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, self.dim), dtype=np.float32)

        keys = [_text_key(text) for text in texts]
        missing = [
            text for text, key in zip(texts, keys) if key not in self._cache
        ]
        if missing:
            vectors = self.inner.embed(missing)
            if vectors.shape[0] != len(missing):
                raise RuntimeError("the embedding backend returned the wrong number of vectors")
            if vectors.shape[1] != self.dim and self._cache:
                # The model changed its width under us: the old vectors are
                # meaningless now, so start again.
                self._cache = {}
                missing = list(texts)
                vectors = self.inner.embed(missing)
                keys = [_text_key(text) for text in texts]
            self.dim = int(vectors.shape[1])
            for key, vector in zip([_text_key(text) for text in missing], vectors):
                self._cache[key] = np.asarray(vector, dtype=np.float32)
            self._save()

        rows = np.asarray([self._cache[key] for key in keys], dtype=np.float32)
        return _normalize(rows)


def _text_key(text: str) -> bytes:
    """A stable key for a piece of text."""

    return hashlib.blake2b(text.encode("utf-8"), digest_size=16).digest()


def _slug(value: str) -> str:
    keep = [c if c.isalnum() or c in ".-_" else "-" for c in (value or "model")]
    return ("".join(keep) or "model")[:60]


def build_backend(settings: Settings) -> EmbeddingBackend:
    """Pick an embedding backend, honouring ``settings.embedding_backend``."""

    choice = (settings.embedding_backend or "auto").lower()
    cache_dir = Path(settings.cache_dir) / "fastembed"

    if choice == "hash":
        return HashEmbeddingBackend(dim=settings.embedding_dim)

    if choice == "ollama":
        model = settings.embedding_model or "nomic-embed-text"
        return OllamaEmbeddingBackend(model=model, host=settings.ollama_host)

    if choice == "fastembed":
        model = settings.embedding_model or DEFAULT_FASTEMBED_MODEL
        return FastEmbedBackend(model=model, cache_dir=cache_dir)

    # auto
    if os.environ.get("CAMPUS_PU_FORCE_HASH") == "1":
        return HashEmbeddingBackend(dim=settings.embedding_dim)
    try:
        model = settings.embedding_model or DEFAULT_FASTEMBED_MODEL
        return FastEmbedBackend(model=model, cache_dir=cache_dir)
    except Exception:
        pass
    if settings.embedding_model and ollama_available(settings.ollama_host):
        return OllamaEmbeddingBackend(
            model=settings.embedding_model, host=settings.ollama_host
        )
    return HashEmbeddingBackend(dim=settings.embedding_dim)
