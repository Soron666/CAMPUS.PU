"""Chunking, provenance and the document store."""

from __future__ import annotations

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from campus_pu.config import Settings
from campus_pu.corpus.chunker import chunk_document
from campus_pu.corpus.loaders import load_document
from campus_pu.corpus.models import Document
from campus_pu.corpus.pipeline import build_corpus
from campus_pu.corpus.store import IndexStore


class TestLoaders(unittest.TestCase):
    def test_plain_text(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "note.txt"
            path.write_text("First paragraph.\n\nSecond paragraph.", encoding="utf-8")
            loaded = load_document(path)
            self.assertEqual(loaded.source_type, "txt")
            self.assertEqual(len(loaded.pages), 2)

    def test_markdown_sections(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "doc.md"
            path.write_text(
                "# Heading One\n\nBody of one.\n\n## Heading Two\n\nBody of two.",
                encoding="utf-8",
            )
            loaded = load_document(path)
            sections = [page.section for page in loaded.pages]
            self.assertIn("Heading One", sections)
            self.assertIn("Heading Two", sections)

    def test_html_is_stripped(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "page.html"
            path.write_text(
                "<html><head><title>Test Page</title>"
                "<script>var x=1;</script></head>"
                "<body><h1>Visible</h1><p>Body text here.</p></body></html>",
                encoding="utf-8",
            )
            loaded = load_document(path)
            self.assertEqual(loaded.source_type, "html")
            self.assertEqual(loaded.title, "Test Page")
            self.assertNotIn("var x=1", loaded.text)
            self.assertIn("Body text here", loaded.text)


class TestChunker(unittest.TestCase):
    def _document(self, title="Doc", doc_id="doc-1"):
        return Document(
            doc_id=doc_id,
            title=title,
            path="x",
            source_type="txt",
            authority="official",
        )

    def test_chunks_carry_provenance(self):
        from campus_pu.corpus.loaders import LoadedDocument, Page

        loaded = LoadedDocument(
            text="alpha beta gamma",
            pages=[Page(text="alpha beta gamma", page=3, section="Intro")],
            title="Doc",
            source_type="pdf",
        )
        chunks = chunk_document(self._document(), loaded)
        self.assertEqual(len(chunks), 1)
        self.assertEqual(chunks[0].page, 3)
        self.assertEqual(chunks[0].section, "Intro")
        self.assertEqual(chunks[0].doc_id, "doc-1")
        self.assertTrue(chunks[0].tokens)

    def test_chunk_never_spans_a_page_boundary(self):
        from campus_pu.corpus.loaders import LoadedDocument, Page

        pages = [Page(text=f"page {n} content " * 40, page=n) for n in range(1, 6)]
        loaded = LoadedDocument(text="", pages=pages, title="Doc", source_type="pdf")
        chunks = chunk_document(self._document(), loaded, max_chars=400, overlap=50)
        self.assertTrue(chunks)
        for chunk in chunks:
            self.assertIsNotNone(chunk.page)
        # Every chunk's text must come from its own page's text only.
        for chunk in chunks:
            self.assertIn(f"page {chunk.page}", chunk.text)

    def test_long_block_is_split(self):
        from campus_pu.corpus.loaders import LoadedDocument, Page

        body = "Sentence number one is here. " * 60
        loaded = LoadedDocument(
            text=body,
            pages=[Page(text=body)],
            title="Doc",
            source_type="txt",
        )
        chunks = chunk_document(self._document(), loaded, max_chars=300, min_chars=40)
        self.assertGreater(len(chunks), 1)

    def test_chunk_ids_are_unique_and_ordered(self):
        from campus_pu.corpus.loaders import LoadedDocument, Page

        pages = [Page(text=f"para {n} " * 30, page=n) for n in range(1, 4)]
        loaded = LoadedDocument(text="", pages=pages, title="Doc", source_type="pdf")
        chunks = chunk_document(self._document(), loaded, max_chars=200)
        ids = [chunk.chunk_id for chunk in chunks]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual([chunk.ordinal for chunk in chunks], list(range(len(chunks))))

    def test_locator_reads_well(self):
        from campus_pu.corpus.loaders import LoadedDocument, Page

        loaded = LoadedDocument(
            text="body",
            pages=[Page(text="body", page=7, section="Fees")],
            title="Academic Calendar",
            source_type="pdf",
        )
        chunk = chunk_document(self._document(title="Academic Calendar"), loaded)[0]
        self.assertIn("Academic Calendar", chunk.locator)
        self.assertIn("Fees", chunk.locator)
        self.assertIn("p. 7", chunk.locator)


class TestPipelineAndStore(unittest.TestCase):
    def test_build_and_reload(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            corpus = root / "corpus"
            corpus.mkdir()
            (corpus / "a.txt").write_text("Hostel allocation form details here.", encoding="utf-8")
            (corpus / "b.txt").write_text("Library opening hours are nine to six.", encoding="utf-8")
            (corpus / "a.txt.meta.json").write_text(
                '{"title": "Hostel Notice", "authority": "official"}', encoding="utf-8"
            )

            settings = Settings.from_env(root=root)
            settings.embedding_backend = "hash"
            result = build_corpus(settings)

            self.assertEqual(result.documents, 2)
            self.assertGreater(result.chunks, 0)

            store = IndexStore(settings)
            self.assertTrue(store.exists())
            index = store.load()
            self.assertEqual(len(index.documents), 2)
            self.assertEqual(len(index.chunks), result.chunks)
            self.assertIsNotNone(index.embeddings)
            self.assertEqual(index.embeddings.shape[0], len(index.chunks))
            titles = {document.title for document in index.documents}
            self.assertIn("Hostel Notice", titles)

    def test_meta_sidecar_is_used(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            corpus = root / "corpus"
            corpus.mkdir()
            (corpus / "x.txt").write_text("Some content about fees.", encoding="utf-8")
            (corpus / "x.txt.meta.json").write_text(
                '{"title": "Fee Schedule", "authority": "official", "url": "https://example.org"}',
                encoding="utf-8",
            )
            settings = Settings.from_env(root=root)
            settings.embedding_backend = "hash"
            build_corpus(settings)
            index = IndexStore(settings).load()
            self.assertEqual(index.documents[0].title, "Fee Schedule")
            self.assertEqual(index.documents[0].url, "https://example.org")

    def test_unsupported_files_are_ignored(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            corpus = root / "corpus"
            corpus.mkdir()
            (corpus / "note.md").write_text("Markdown content.", encoding="utf-8")
            (corpus / "data.bin").write_bytes(b"\x00\x01")
            settings = Settings.from_env(root=root)
            settings.embedding_backend = "hash"
            result = build_corpus(settings)
            self.assertEqual(result.documents, 1)


if __name__ == "__main__":
    unittest.main()
