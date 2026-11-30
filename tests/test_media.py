"""Reading the files that arrive on WhatsApp."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from campus_pu.integrations import media as media_api


class TestTheKindOfFile(unittest.TestCase):
    """The kind is read from the name first and the mime type second."""

    def test_the_known_extensions(self):
        self.assertEqual(media_api.media_kind("notice.pdf"), "pdf")
        self.assertEqual(media_api.media_kind("photo.JPG"), "image")
        self.assertEqual(media_api.media_kind("marks.xlsx"), "spreadsheet")
        self.assertEqual(media_api.media_kind("marks.xls"), "spreadsheet")
        self.assertEqual(media_api.media_kind("sheet.csv"), "spreadsheet")
        self.assertEqual(media_api.media_kind("letter.docx"), "document")
        self.assertEqual(media_api.media_kind("notes.txt"), "text")

    def test_an_unknown_name_with_a_known_mime_type(self):
        self.assertEqual(
            media_api.media_kind("download", "application/pdf"), "pdf"
        )
        self.assertEqual(media_api.media_kind("download", "image/png"), "image")

    def test_a_mime_type_with_a_charset(self):
        self.assertEqual(
            media_api.media_kind("download", "text/csv; charset=utf-8"), "spreadsheet"
        )

    def test_something_unknown(self):
        self.assertEqual(media_api.media_kind("thing.bin"), "unknown")


class TestReading(unittest.TestCase):
    """A file is read into text, or the reason it could not be read."""

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.root = Path(self.folder.name)

    def tearDown(self):
        self.folder.cleanup()

    def test_a_text_file(self):
        path = self.root / "notes.txt"
        path.write_text("The exam is on the 18th.", encoding="utf-8")
        document = media_api.read_media(path)
        self.assertIn("18th", document.text)
        self.assertEqual(document.kind, "text")
        self.assertGreater(document.size, 0)
        self.assertEqual(document.note, "")

    def test_a_csv_file(self):
        path = self.root / "marks.csv"
        path.write_text("code,mark\nCSE401,78\n", encoding="utf-8")
        document = media_api.read_media(path)
        self.assertIn("CSE401", document.text)
        self.assertEqual(document.kind, "spreadsheet")

    def test_a_file_that_is_not_there(self):
        with self.assertRaises(FileNotFoundError):
            media_api.read_media(self.root / "nothing.pdf")

    def test_an_empty_file(self):
        path = self.root / "empty.txt"
        path.write_text("", encoding="utf-8")
        document = media_api.read_media(path)
        self.assertEqual(document.text, "")
        self.assertIn("empty", document.note)

    def test_an_old_word_document(self):
        path = self.root / "letter.doc"
        path.write_bytes(b"\xd0\xcf\x11\xe0 not really a document")
        document = media_api.read_media(path)
        self.assertEqual(document.text, "")
        self.assertIn(".doc", document.note)

    def test_an_old_spreadsheet(self):
        path = self.root / "marks.xls"
        path.write_bytes(b"\xd0\xcf\x11\xe0 not really a spreadsheet")
        document = media_api.read_media(path)
        self.assertEqual(document.text, "")
        self.assertIn(".xls", document.note)

    def test_a_broken_pdf_does_not_raise(self):
        path = self.root / "notice.pdf"
        path.write_bytes(b"%PDF-1.4 this is not really a pdf")
        document = media_api.read_media(path)
        self.assertIsInstance(document.text, str)
        self.assertEqual(document.kind, "pdf")

    def test_the_text_is_capped(self):
        path = self.root / "long.txt"
        path.write_text("x" * 5000, encoding="utf-8")
        document = media_api.read_media(path, max_chars=100)
        self.assertEqual(len(document.text), 100)
        self.assertTrue(document.truncated)

    def test_odd_bytes_do_not_raise(self):
        path = self.root / "odd.txt"
        path.write_bytes(b"hello \xff\xfe world")
        document = media_api.read_media(path)
        self.assertIn("hello", document.text)


class TestTheDirectory(unittest.TestCase):
    """Every file in a directory is read, and the ones that fail are named."""

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.root = Path(self.folder.name)

    def tearDown(self):
        self.folder.cleanup()

    def test_the_files_are_read(self):
        (self.root / "one.txt").write_text("first", encoding="utf-8")
        (self.root / "two.txt").write_text("second", encoding="utf-8")
        found = media_api.read_media_dir(self.root)
        self.assertEqual(len(found), 2)
        self.assertEqual({document.name for document in found}, {"one.txt", "two.txt"})

    def test_a_directory_that_is_not_there(self):
        self.assertEqual(media_api.read_media_dir(self.root / "nothing"), [])


class TestTheSentence(unittest.TestCase):
    """One sentence about a file, for the chat."""

    def test_a_file_that_was_read(self):
        path_text = "A text file called \"notes.txt\", 4 KB -- I read it."
        document = media_api.MediaDocument(
            path="notes.txt", name="notes.txt", kind="text", size=4096, text="hello"
        )
        self.assertEqual(media_api.describe(document), path_text)

    def test_a_file_that_could_not_be_read(self):
        document = media_api.MediaDocument(
            path="letter.doc",
            name="letter.doc",
            kind="document",
            note="I could not read it.",
        )
        self.assertIn("letter.doc", media_api.describe(document))
        self.assertIn("could not read", media_api.describe(document))

    def test_a_pdf_with_pages(self):
        document = media_api.MediaDocument(
            path="n.pdf", name="n.pdf", kind="pdf", size=100, text="x", pages=3
        )
        self.assertIn("3 pages", media_api.describe(document))


class TestTheFileName(unittest.TestCase):
    """A name from a group chat is made safe before it is used."""

    def test_a_path_is_flattened(self):
        name = media_api.media_file_name("../../etc/passwd.pdf")
        self.assertNotIn("/", name)
        self.assertNotIn("..", name)
        self.assertTrue(name.endswith(".pdf"))

    def test_the_extension_is_kept(self):
        self.assertTrue(media_api.media_file_name("Exam Notice.pdf").endswith(".pdf"))

    def test_an_unknown_extension_is_dropped(self):
        self.assertFalse(media_api.media_file_name("thing.exe").endswith(".exe"))

    def test_an_empty_name_still_gives_a_name(self):
        self.assertTrue(media_api.media_file_name(""))


if __name__ == "__main__":
    unittest.main()
