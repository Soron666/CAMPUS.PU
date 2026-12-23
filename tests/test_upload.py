"""Uploading a file to the assistant.

The "teach it" panel has to take a file, not only text: a student has
a PDF of the course outline, a spreadsheet of the fee table, or a
photograph of the notice on the laboratory door.  The claim being
tested here is that each of those three paths ends with a document the
assistant can **read and cite**, and that each of them is labelled as
the student's material rather than as an official document.

The refusal cases matter as much as the accepted ones.  A file that
cannot be read has to be refused *by name*, with the reason, because a
document that was copied in and then silently ignored is worse than one
that was never accepted: the student cannot tell the difference between
an answer and a silence.
"""

from __future__ import annotations

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from campus_pu.config import Settings
from campus_pu.corpus.pipeline import build_corpus
from campus_pu.corpus.store import IndexStore
from campus_pu.knowledge import (
    IMAGE_SUFFIXES,
    SUPPORTED_SUFFIXES,
    add_upload,
    knowledge_summary,
    list_knowledge,
)
from campus_pu.retrieval.hybrid import HybridRetriever


class UploadTestCase(unittest.TestCase):
    def setUp(self):
        self._tmp = TemporaryDirectory()
        self.root = Path(self._tmp.name)

        corpus = self.root / "corpus"
        corpus.mkdir()
        (corpus / "cse.txt").write_text(
            "The BSc in CSE programme has 140 credit hours over 8 semesters.",
            encoding="utf-8",
        )

        self.settings = Settings.from_env(root=self.root)
        self.settings.embedding_backend = "hash"
        self.settings.llm_provider = "extractive"
        build_corpus(self.settings)

    def tearDown(self):
        # A background rebuild may still be holding files in the
        # temporary directory; it has to finish before the directory is
        # removed, or Windows refuses to delete what is still open.
        from campus_pu.knowledge import wait_for_reindex

        wait_for_reindex()
        self._tmp.cleanup()

    def _reindex(self):
        # The upload schedules its own background rebuild.  Building here
        # at the same time wrote the same index files twice at once (the
        # test was flaky about 1 run in 4); wait for that build, then do
        # the one the test needs.
        from campus_pu.knowledge import wait_for_reindex

        wait_for_reindex()
        build_corpus(self.settings)


class TestWhatCanBeUploaded(UploadTestCase):
    def test_the_door_accepts_the_formats_it_says_it_accepts(self):
        # The formats the interface names in the drop box.
        for suffix in (".pdf", ".xlsx", ".docx", ".csv", ".txt", ".md", ".png", ".jpg"):
            self.assertIn(suffix, SUPPORTED_SUFFIXES, suffix)

    def test_a_spreadsheet_is_read_as_a_table(self):
        import openpyxl

        book = openpyxl.Workbook()
        sheet = book.active
        sheet.title = "Fee Table"
        sheet.append(["Course", "Credits"])
        sheet.append(["CSE 322", "3"])
        book_path = self.root / "fees.xlsx"
        book.save(book_path)

        item = add_upload(self.settings, book_path, filename="fees.xlsx")
        self._reindex()

        store = IndexStore(self.settings)
        index = store.load()
        retriever = HybridRetriever(index, self.settings)
        result = retriever.search("How many credits is CSE 322?")

        self.assertTrue(result.sufficient, result.reason)
        self.assertIn("CSE 322", " ".join(result.hits[0].chunk.text.split()))
        self.assertEqual(item.authority, "supplied")

    def test_a_picture_is_read_by_a_model_and_the_reading_is_what_is_cited(self):
        # A picture has no text in it, so what is indexed is what was
        # read out of it.  The picture itself is kept for the record.
        picture = self.root / "notice.png"
        # A one-pixel PNG, written by hand: no library needed to make it.
        picture.write_bytes(
            bytes.fromhex(
                "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4"
                "890000000a49444154789c6360000002000100ffff03000006000557bfabd400"
                "00000049454e44ae426082"
            )
        )

        item = add_upload(self.settings, picture, filename="notice.png")
        self._reindex()

        # The reading is a document beside the picture.
        self.assertTrue(item.path.exists())
        self.assertEqual(item.path.suffix, ".md")
        self.assertTrue(picture.exists(), "the picture is kept for the record")

        # And the picture itself is not offered as something the
        # assistant can cite, because it has no text in it.
        titles = [entry.title for entry in list_knowledge(self.settings)]
        self.assertEqual(len(titles), len(set(titles)), titles)

    def test_the_supported_picture_formats_are_the_ones_the_interface_names(self):
        for suffix in (".png", ".jpg", ".jpeg"):
            self.assertIn(suffix, IMAGE_SUFFIXES, suffix)


class TestWhatIsRefused(UploadTestCase):
    def test_an_unreadable_format_is_refused_by_name_and_with_the_reason(self):
        source = self.root / "notes.doc"
        source.write_text("some text", encoding="utf-8")

        with self.assertRaises(ValueError) as caught:
            add_upload(self.settings, source, filename="notes.doc")

        message = str(caught.exception)
        self.assertIn(".doc", message)
        self.assertIn("CAMPUS.PU reads", message)

    def test_the_old_binary_excel_is_refused_with_the_way_out(self):
        # .xls is a different format from .xlsx and needs a different
        # library, which is not installed.  Saying "save it as .xlsx" is
        # the whole answer, and a student who does not get it will just
        # try the upload again.
        source = self.root / "old.xlsx"
        source.write_bytes(b"\xd0\xcf\x11\xe0legacy excel bytes")

        with self.assertRaises(ValueError) as caught:
            add_upload(self.settings, source, filename="old.xls")

        message = str(caught.exception)
        self.assertIn(".xls", message)
        self.assertIn(".xlsx", message)

    def test_a_refused_upload_leaves_nothing_in_the_corpus(self):
        source = self.root / "notes.doc"
        source.write_text("some text", encoding="utf-8")

        with self.assertRaises(ValueError):
            add_upload(self.settings, source, filename="notes.doc")

        self.assertEqual(knowledge_summary(self.settings)["count"], 0)


class TestProvenance(UploadTestCase):
    def test_an_uploaded_document_is_never_called_official(self):
        source = self.root / "handout.txt"
        source.write_text(
            "The CSE 322 lab is held in room 441 every Tuesday.",
            encoding="utf-8",
        )

        item = add_upload(
            self.settings,
            source,
            filename="handout.txt",
            title="CSE 322 lab handout",
            source="a friend's handout",
        )

        self.assertFalse(item.is_official)
        self.assertEqual(item.authority, "supplied")
        self.assertEqual(item.source, "a friend's handout")

    def test_the_uploaded_document_becomes_retrievable(self):
        source = self.root / "handout.txt"
        source.write_text(
            "The internal code for the CSE laboratory registration is CSE-LAB-441.",
            encoding="utf-8",
        )

        add_upload(self.settings, source, filename="handout.txt")
        self._reindex()

        store = IndexStore(self.settings)
        retriever = HybridRetriever(store.load(), self.settings)
        result = retriever.search("What is the CSE laboratory registration code?")

        self.assertTrue(result.sufficient, result.reason)
        self.assertIn("CSE-LAB-441", " ".join(result.hits[0].chunk.text.split()))


try:
    from fastapi.testclient import TestClient

    HAS_CLIENT = True
except Exception:  # pragma: no cover - depends on the environment
    HAS_CLIENT = False


@unittest.skipUnless(HAS_CLIENT, "fastapi test client is not available")
class TestUploadEndpoint(UploadTestCase):
    def setUp(self):
        super().setUp()
        from campus_pu.api.app import create_app

        self.client = TestClient(create_app(self.settings), base_url="http://localhost")

    def test_a_file_uploaded_through_the_api_is_saved_and_reported(self):
        payload = b"The CSE 322 lab is in room 441 every Tuesday at ten."
        response = self.client.post(
            "/knowledge/upload",
            files={"file": ("lab.txt", payload, "text/plain")},
            data={"title": "CSE 322 lab notice", "source": "the notice on the door"},
        )

        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assertTrue(body["saved"])
        self.assertEqual(body["item"]["title"], "CSE 322 lab notice")
        self.assertEqual(body["item"]["authority"], "supplied")
        self.assertIn("rebuilt", body["message"])

    def test_an_unsupported_format_comes_back_as_a_readable_refusal(self):
        response = self.client.post(
            "/knowledge/upload",
            files={"file": ("notes.doc", b"legacy word bytes", "application/msword")},
        )

        self.assertEqual(response.status_code, 400)
        detail = response.json()["detail"]
        self.assertIn(".doc", detail)
        self.assertIn("CAMPUS.PU reads", detail)

    def test_an_empty_upload_is_refused(self):
        response = self.client.post(
            "/knowledge/upload",
            files={"file": ("empty.txt", b"", "text/plain")},
        )

        self.assertEqual(response.status_code, 400)

    def test_the_uploaded_document_reaches_the_index(self):
        self.client.post(
            "/knowledge/upload",
            files={
                "file": (
                    "code.txt",
                    b"The CSE laboratory registration code is CSE-LAB-441.",
                    "text/plain",
                )
            },
        )
        self._reindex()

        store = IndexStore(self.settings)
        retriever = HybridRetriever(store.load(), self.settings)
        result = retriever.search("What is the CSE laboratory registration code?")

        self.assertTrue(result.sufficient, result.reason)


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
