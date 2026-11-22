"""The same page saved under several addresses is one page.

A crawl of the university's site saved the admissions page ten times: the
landing page, the tuition-fee page, the scholarship page, the procedure
page and half a dozen others were all the same document, fetched through
a menu that the crawler followed by accident.  Each copy was 240 KB of
the same text.

Left alone, the index would carry ten copies of one page -- so a question
about the tuition fee would retrieve ten passages saying the same thing,
and the bundle would carry 2.4 MB of nothing.  The builder now indexes
identical content once and keeps the other addresses on the document, so
a citation can still be checked against the precise page.
"""

from __future__ import annotations

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from campus_pu.config import Settings
from campus_pu.corpus.pipeline import build_corpus


class TestDuplicatePages(unittest.TestCase):
    def setUp(self):
        self._tmp = TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.corpus = self.root / "corpus"
        self.corpus.mkdir()

        body = (
            "<html><head><title>Admissions</title></head><body>"
            "<h1>Tuition Fee</h1>"
            "<p>The BSc in CSE tuition fee is 4700 taka per credit, "
            "747800 taka in total.</p>"
            "</body></html>"
        )
        for name in ("apply", "tuition-fee", "scholarship", "procedure"):
            (self.corpus / f"admissions-{name}.html").write_text(body, encoding="utf-8")
            (self.corpus / f"admissions-{name}.html.meta.json").write_text(
                '{"title": "Admissions", "url": "https://example.edu/admissions/'
                + name
                + '"}',
                encoding="utf-8",
            )

        self.settings = Settings.from_env(root=self.root)
        self.settings.embedding_backend = "hash"

    def tearDown(self):
        self._tmp.cleanup()

    def test_identical_content_is_indexed_once(self):
        result = build_corpus(self.settings)

        self.assertEqual(len(result.document_list), 1)

    def test_the_other_addresses_are_kept_on_the_document(self):
        result = build_corpus(self.settings)

        document = result.document_list[0]
        self.assertEqual(len(document.alt_urls), 3)
        self.assertIn("https://example.edu/admissions/tuition-fee", document.alt_urls)

    def test_the_chunks_carry_the_addresses_so_a_citation_stands_alone(self):
        result = build_corpus(self.settings)

        self.assertTrue(result.chunk_list)
        for chunk in result.chunk_list:
            self.assertEqual(len(chunk.alt_urls), 3)

    def test_the_content_is_not_lost(self):
        result = build_corpus(self.settings)

        joined = " ".join(chunk.text for chunk in result.chunk_list)
        self.assertIn("747800", joined)

    def test_different_content_is_not_merged(self):
        (self.corpus / "other.html").write_text(
            "<html><head><title>Library</title></head><body>"
            "<h1>Library</h1><p>The library opens at 8am and closes at 10pm.</p>"
            "</body></html>",
            encoding="utf-8",
        )

        result = build_corpus(self.settings)

        self.assertEqual(len(result.document_list), 2)


if __name__ == "__main__":
    unittest.main()
