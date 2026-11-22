"""The corpus builder: files in, index out.

``campus_pu.corpus.pipeline`` turns a directory of documents into a
searchable index.  Each document may carry a sidecar ``.meta.json`` file
that records its title, authority, source URL and publication date -- the
provenance that a citation needs.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

import numpy as np

from ..config import Settings
from ..knowledge import MANUAL_DIRNAME
from ..retrieval.dense import CachedEmbeddingBackend, EmbeddingBackend, build_backend
from ..util import now_iso, read_json, slugify, stable_hash
from .boilerplate import filter_boilerplate
from .chunker import chunk_document
from .loaders import Page, load_document
from .models import Chunk, Document
from .store import IndexStore

SUPPORTED_SUFFIXES = {".pdf", ".txt", ".md", ".markdown", ".html", ".htm", ".docx", ".csv"}
#: The formats the knowledge layer can also take: a spreadsheet is read
#: with ``openpyxl``, and a picture is read by a model that can see and
#: indexed as the text that came out of it.
SUPPORTED_SUFFIXES |= {".xlsx", ".xlsm"}


@dataclass
class BuildResult:
    """What a build produced."""

    documents: int = 0
    chunks: int = 0
    skipped: list[str] = field(default_factory=list)
    manifest: dict[str, Any] = field(default_factory=dict)
    document_list: list[Document] = field(default_factory=list)
    chunk_list: list[Chunk] = field(default_factory=list)

    def summary(self) -> str:
        return (
            f"{self.documents} documents -> {self.chunks} chunks "
            f"({self.manifest.get('embedding_backend', 'none')} embeddings)"
        )


def _sidecar_meta(path: Path) -> dict[str, Any]:
    """Read ``<name>.meta.json`` if it sits next to the document."""

    for candidate in (
        path.with_suffix(path.suffix + ".meta.json"),
        path.with_suffix(".meta.json"),
    ):
        if candidate.exists():
            data = read_json(candidate, {}) or {}
            if isinstance(data, dict):
                return data
    return {}


def relative_path(path: Path, root: Path) -> str:
    """The path of a document, relative to the project.

    The index ships with the bundle, and the bundle lands on somebody
    else's computer.  An absolute path written into the index names a
    folder that does not exist there, and it also puts the name of the
    machine that built the bundle into a file the supervisor may well
    open.  So the index stores the path the way the project itself
    spells it -- ``corpus/web/about.html`` -- and the same string is
    what the document id is built from, which is what makes the index
    identical on every machine.

    A path outside the project keeps its absolute form: it is not part
    of the bundle, and pretending otherwise would hide where it came
    from.
    """

    try:
        return str(Path(path).resolve().relative_to(Path(root).resolve()))
    except ValueError:
        return str(path)


def discover_documents(corpus_dir: Path) -> list[Path]:
    """Every supported document under ``corpus_dir``, in a stable order."""

    if not corpus_dir.exists():
        return []
    found: list[Path] = []
    for path in sorted(corpus_dir.rglob("*")):
        if not path.is_file():
            continue
        if path.suffix.lower() not in SUPPORTED_SUFFIXES:
            continue
        if path.name.endswith(".meta.json"):
            continue
        found.append(path)
    return found


def build_corpus(
    settings: Settings,
    *,
    backend: EmbeddingBackend | None = None,
    paths: Iterable[Path] | None = None,
    progress: bool = False,
) -> BuildResult:
    """Load, chunk, embed and persist the corpus."""

    corpus_dir = Path(settings.corpus_dir)
    files = list(paths) if paths is not None else discover_documents(corpus_dir)
    root = Path(settings.root)

    documents: list[Document] = []
    chunks: list[Chunk] = []
    skipped: list[str] = []
    loaded_pairs: list[tuple[Document, LoadedDocument]] = []

    # A crawl can save the same page under several URLs -- the admissions
    # page, for instance, is reachable at /apply, /apply/tuition-fee and
    # half a dozen others, and every one of them was saved whole.  Indexing
    # the same content ten times makes the retriever return ten copies of
    # one answer and wastes the bundle's size, so identical content is
    # indexed once and the extra addresses are kept on the document.
    by_content: dict[str, Document] = {}

    for path in files:
        meta = _sidecar_meta(path)
        title = meta.get("title") or None
        try:
            loaded = load_document(path, title=title)
        except Exception as error:
            skipped.append(f"{path.name}: {type(error).__name__}: {error}")
            continue

        if not loaded.text.strip():
            skipped.append(f"{path.name}: no extractable text")
            continue

        # The document id has to be the same on every machine, or a
        # bundle that ships an index would disagree with the index the
        # student builds on their own computer.  It is therefore built
        # from the path *relative to the project*, not from the absolute
        # path: "corpus/web/about.html" is the same document in a
        # university library in Dhaka and in a folder called
        # "C:\Users\Someone\Downloads".
        relative = relative_path(path, root)
        doc_id = meta.get("doc_id") or f"{slugify(title or loaded.title)}-{stable_hash(relative, length=6)}"
        document = Document(
            doc_id=doc_id,
            title=title or loaded.title,
            path=relative,
            source_type=loaded.source_type,
            authority=meta.get("authority", "official"),
            url=meta.get("url"),
            publisher=meta.get("publisher", "Presidency University"),
            published=meta.get("published"),
            retrieved_at=meta.get("retrieved_at", now_iso()),
            page_count=loaded.page_count,
            checksum=loaded.checksum,
            notes=meta.get("notes", ""),
        )

        content_key = hashlib.sha256(
            re.sub(r"\s+", " ", loaded.text).strip().encode("utf-8")
        ).hexdigest()
        twin = by_content.get(content_key)
        if twin is not None:
            if document.url and document.url not in twin.alt_urls:
                twin.alt_urls.append(document.url)
            skipped.append(f"{path.name}: same content as {twin.title}")
            continue
        by_content[content_key] = document

        loaded_pairs.append((document, loaded))

    # --- remove site furniture that repeats across documents ---
    boilerplate_stats = {"removed": 0, "kept": 0, "distinct_blocks": 0}
    text_like = {"txt", "md", "html"}
    filterable = [
        (index, loaded.pages)
        for index, (document, loaded) in enumerate(loaded_pairs)
        if document.source_type in text_like
        # Material the student supplied is never filtered.  The filter
        # exists to scrape site furniture off crawled web pages; applying
        # it to a correction or a lecture note could delete the one line
        # the student wanted the assistant to remember.
        and MANUAL_DIRNAME not in Path(document.path).parts
    ]
    if len(filterable) >= 2:
        kept_indices, boilerplate_stats = filter_boilerplate(
            [[page.text for page in pages] for _, pages in filterable]
        )
        for (index, pages), survivors in zip(filterable, kept_indices):
            document, loaded = loaded_pairs[index]
            kept_pages = [pages[position] for position in survivors]
            loaded.pages = kept_pages
            loaded.text = "\n\n".join(page.text for page in kept_pages)

    for document, loaded in loaded_pairs:
        document_chunks = chunk_document(
            document,
            loaded,
            max_chars=settings.chunk_chars,
            overlap=settings.chunk_overlap,
            min_chars=settings.chunk_min_chars,
        )
        if not document_chunks:
            skipped.append(f"{document.title}: produced no chunks")
            continue

        documents.append(document)
        chunks.extend(document_chunks)
        if progress:
            print(f"  + {document.title}  ({len(document_chunks)} chunks)")

    embeddings: np.ndarray | None = None
    backend_used = "none"
    model_used = ""
    if chunks:
        resolved = backend or build_backend(settings)
        # The cache is what makes "teach it, then ask it" work: only the
        # passages that are new get embedded, so a re-index after one
        # correction takes seconds instead of four minutes.
        resolved = CachedEmbeddingBackend(resolved, Path(settings.cache_dir))
        backend_used = resolved.name
        model_used = resolved.model
        try:
            embeddings = resolved.embed([chunk.text for chunk in chunks])
        except Exception as error:
            embeddings = None
            backend_used = f"{resolved.name} (failed: {type(error).__name__})"

    store = IndexStore(settings)
    manifest = store.save(
        documents,
        chunks,
        embeddings,
        embedding_backend=backend_used,
        embedding_model=model_used,
        extra={"boilerplate": boilerplate_stats},
    )

    return BuildResult(
        documents=len(documents),
        chunks=len(chunks),
        skipped=skipped,
        manifest=manifest,
        document_list=documents,
        chunk_list=chunks,
    )
