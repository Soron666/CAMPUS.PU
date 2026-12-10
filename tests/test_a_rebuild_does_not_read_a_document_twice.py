"""A rebuild does not read the same document twice.

The reply the student gets was about a minute late, and the minute was
spent waiting for the index to be rebuilt.  The rebuild was reading
every PDF in the corpus again -- the exam routines are read by OCR, and
reading them takes half a minute -- and a rebuild was started by every
message that arrived in a group chat, so the index was almost always
being rebuilt.

So the text of a document is kept between builds, against the file it
came from: its size and the moment it was last written.  A document
that has not changed is read from the cache, and a document that has
changed is read again.

Run:
    python run_tests.py
"""

from __future__ import annotations

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from campus_pu.config import Settings
from campus_pu.corpus.pipeline import CachedLoader, build_corpus


class TestTheLoaderKeepsTheText(unittest.TestCase):
    """The text of a document is kept between builds."""

    def setUp(self):
        self._tmp = TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.corpus = self.root / "corpus"
        (self.corpus / "web").mkdir(parents=True)
        self.page = self.corpus / "web" / "about.html"
        self.page.write_text(
            "<html><head><title>About</title></head>"
            "<body><p>The university is in Dhaka.</p></body></html>",
            encoding="utf-8",
        )
        self.settings = Settings.from_env(root=self.root)
        self.settings.embedding_backend = "hash"

    def tearDown(self):
        self._tmp.cleanup()

    def loader(self) -> CachedLoader:
        return CachedLoader(self.root / ".cache")

    def test_the_second_read_comes_from_the_cache(self):
        loader = self.loader()
        first = loader.load(self.page)
        second = loader.load(self.page)
        self.assertEqual(first.text, second.text)
        self.assertEqual(loader.hits, 1)
        self.assertEqual(loader.misses, 1)

    def test_a_document_that_changed_is_read_again(self):
        loader = self.loader()
        loader.load(self.page)
        self.page.write_text(
            "<html><body><p>It moved to Motijheel.</p></body></html>",
            encoding="utf-8",
        )
        again = loader.load(self.page)
        self.assertIn("Motijheel", again.text)
        self.assertEqual(loader.misses, 2)

    def test_the_title_comes_from_the_caller_and_not_from_the_cache(self):
        """The sidecar can change without the document changing."""

        loader = self.loader()
        loader.load(self.page, title="About the University")
        again = loader.load(self.page, title="About the University")
        self.assertEqual(again.title, "About the University")
        other = loader.load(self.page, title="About Presidency")
        self.assertEqual(other.title, "About Presidency")

    def test_the_pages_are_kept_as_well_as_the_text(self):
        loader = self.loader()
        loader.load(self.page)
        again = loader.load(self.page)
        self.assertEqual(
            [page.text for page in again.pages],
            [page.text for page in loader.load(self.page).pages],
        )
        self.assertTrue(again.pages)

    def test_a_cache_that_is_gone_is_built_again(self):
        """A cache that has gone stale is never the reason an answer is
        wrong."""

        loader = self.loader()
        loader.load(self.page)
        for path in (self.root / ".cache" / "loaded").glob("*.json"):
            path.unlink()
        again = self.loader().load(self.page)
        self.assertIn("Dhaka", again.text)


class TestTheBuildUsesTheCache(unittest.TestCase):
    """The builder itself goes through the cache."""

    def setUp(self):
        self._tmp = TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.corpus = self.root / "corpus"
        (self.corpus / "web").mkdir(parents=True)
        (self.corpus / "web" / "about.html").write_text(
            "<html><head><title>About</title></head>"
            "<body><p>The university is in Dhaka.</p></body></html>",
            encoding="utf-8",
        )
        self.settings = Settings.from_env(root=self.root)
        self.settings.embedding_backend = "hash"

    def tearDown(self):
        self._tmp.cleanup()

    def test_the_index_is_built_from_the_corpus(self):
        result = build_corpus(self.settings)
        self.assertEqual(result.documents, 1)
        self.assertTrue(result.chunks)
        self.assertTrue((self.root / ".cache" / "loaded").is_dir())


if __name__ == "__main__":
    unittest.main()
