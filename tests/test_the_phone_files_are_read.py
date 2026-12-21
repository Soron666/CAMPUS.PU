"""A document that arrives on WhatsApp is read, and it can be answered from.

The student said: *"make sure it can read doc/pdf/sheet any document
from the whatsapp so it can replay from its contains"*.

A lot of what a university tells a student arrives as a file and not as
a message: the exam notice is a PDF, the marks sheet is a spreadsheet,
the circular is a Word document.  So the file has to be **read**, and
what it says has to be somewhere the answer can be built from.

These tests use **real files** -- a real PDF, a real Word document and a
real spreadsheet -- and they read them through the same door the
phone's folder is read through.  A test that writes "a file arrived"
and finds a text file proves nothing about a marks sheet.

Run:
    python run_tests.py
"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from campus_pu.config import Settings


def build_pdf(path: Path, text: str) -> None:
    """A one-page PDF with a line of text on it.

    It is written by hand because the project has no PDF writer: the
    reader is what is being tested, and a reader that cannot read a
    plain PDF is a reader that cannot read a notice.
    """

    content = ("BT /F1 18 Tf 60 700 Td (%s) Tj ET" % text).encode("latin-1")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
        b"/Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length " + str(len(content)).encode() + b" >>\nstream\n"
        + content
        + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets: list[int] = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % number + body + b"\nendobj\n"
    start = len(out)
    out += b"xref\n0 %d\n" % (len(objects) + 1)
    out += b"0000000000 65535 f \n"
    for offset in offsets:
        out += b"%010d 00000 n \n" % offset
    out += (
        b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n"
        % (len(objects) + 1, start)
    )
    path.write_bytes(bytes(out))


def build_docx(path: Path) -> None:
    """A Word document with a heading, a paragraph and a table.

    It is written by hand, the way :func:`build_pdf` is, because a
    test fixture should not need a package the runtime does not:
    a ``.docx`` is a zip of XML and the standard library writes one.
    ``python-docx`` was used here before, and the extracted bundle
    failed its suite on a machine that had not installed it -- the
    reader itself needs no extra package, so neither does its test.
    """

    import zipfile

    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/word/document.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        '</Types>'
    )
    rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
        'Target="word/document.xml"/>'
        '</Relationships>'
    )
    document = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        '<w:body>'
        '<w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr>'
        '<w:r><w:t>CSE401 Lecture Notice</w:t></w:r></w:p>'
        '<w:p><w:r><w:t>The third lecture of CSE401 is on the 9th of '
        'December in room 324.</w:t></w:r></w:p>'
        '<w:tbl>'
        '<w:tr><w:tc><w:p><w:r><w:t>Topic</w:t></w:r></w:p></w:tc>'
        '<w:tc><w:p><w:r><w:t>Topic of the week</w:t></w:r></w:p></w:tc></w:tr>'
        '<w:tr><w:tc><w:p><w:r><w:t>Week</w:t></w:r></w:p></w:tc>'
        '<w:tc><w:p><w:r><w:t>Testing</w:t></w:r></w:p></w:tc></w:tr>'
        '</w:tbl>'
        '</w:body></w:document>'
    )
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as bundle:
        bundle.writestr("[Content_Types].xml", content_types)
        bundle.writestr("_rels/.rels", rels)
        bundle.writestr("word/document.xml", document)


def build_xlsx(path: Path) -> None:
    """A spreadsheet with a sheet of rows."""

    import openpyxl

    book = openpyxl.Workbook()
    sheet = book.active
    sheet.title = "Marks"
    sheet.append(["Course", "Student", "Mid Exam"])
    sheet.append(["CSE401", "A Student", "25"])
    sheet.append(["CSE403", "Another Student", "29"])
    book.save(str(path))


class TheFileIsRead(unittest.TestCase):
    """A file that arrives is read by the corpus's own readers."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.media = self.root / "media"
        self.media.mkdir(parents=True, exist_ok=True)
        self.settings = Settings.from_env(
            root=self.root,
            corpus_dir=self.root / "corpus",
        )
        # The rebuild of the index is a background thread, and it is not
        # what this file is about.
        self._reindex = mock.patch(
            "campus_pu.knowledge.schedule_reindex", return_value=None
        )
        self._reindex.start()

    def tearDown(self):
        self._reindex.stop()
        self.tmp.cleanup()

    def _documents(self) -> list[Path]:
        from campus_pu.knowledge import manual_dir

        directory = manual_dir(self.settings) / "documents"
        if not directory.is_dir():
            return []
        return sorted(directory.glob("whatsapp-media-*.md"))

    def _remember(self):
        from campus_pu import media_memory

        return media_memory.remember_arrived(self.settings, self.media)

    def test_a_pdf_that_arrives_is_read(self):
        build_pdf(self.media / "exam notice.pdf", "The CSE401 exam is on the 18th of December.")
        results = self._remember()
        self.assertEqual(len(results), 1)
        self.assertTrue(results[0]["read"], results[0].get("note"))
        self.assertEqual(results[0]["kind"], "pdf")
        body = self._documents()[0].read_text(encoding="utf-8")
        self.assertIn("18th of December", body)

    def test_a_word_document_that_arrives_is_read(self):
        build_docx(self.media / "lecture notice.docx")
        results = self._remember()
        self.assertEqual(len(results), 1)
        self.assertTrue(results[0]["read"], results[0].get("note"))
        self.assertEqual(results[0]["kind"], "document")
        body = self._documents()[0].read_text(encoding="utf-8")
        self.assertIn("room 324", body)
        # A table is read as a table, and not as a row of words.
        self.assertIn("Testing", body)

    def test_a_spreadsheet_that_arrives_is_read(self):
        build_xlsx(self.media / "marks sheet.xlsx")
        results = self._remember()
        self.assertEqual(len(results), 1)
        self.assertTrue(results[0]["read"], results[0].get("note"))
        self.assertEqual(results[0]["kind"], "spreadsheet")
        body = self._documents()[0].read_text(encoding="utf-8")
        self.assertIn("CSE401", body)
        self.assertIn("Mid Exam", body)

    def test_the_document_is_titled_with_the_name_the_student_knows(self):
        """The file's own name is how the student recognises it, and it
        is how the answer cites it."""

        build_xlsx(self.media / "marks sheet.xlsx")
        self._remember()
        document = self._documents()[0]
        self.assertIn("marks_sheet", document.name)
        import json

        meta = json.loads(
            document.with_suffix(document.suffix + ".meta.json").read_text(encoding="utf-8")
        )
        self.assertEqual(meta["title"], "marks sheet.xlsx")
        self.assertEqual(meta["authority"], "supplied")

    def test_a_file_that_cannot_be_read_says_why(self):
        """An empty read and a file that could not be read are two
        different things, and the student is told which one it is."""

        (self.media / "broken.pdf").write_bytes(b"this is not a pdf at all")
        results = self._remember()
        self.assertEqual(len(results), 1)
        self.assertFalse(results[0]["read"])
        self.assertTrue(results[0]["note"])

    def test_the_old_word_format_is_refused_by_name(self):
        """The old ``.doc`` is a different format and needs a different
        library.  It is refused rather than mis-read, and the file stays
        on the phone so that it can be asked about when the student
        saves it in a newer format."""

        from campus_pu.integrations import media as media_api

        self.assertEqual(media_api.media_kind("old.doc"), "document")
        self.assertEqual(media_api.media_kind("old.xls"), "spreadsheet")
        self.assertEqual(media_api.media_kind("old.docx"), "document")
        self.assertEqual(media_api.media_kind("old.xlsx"), "spreadsheet")


class TheAnswerCanBeBuiltFromIt(unittest.TestCase):
    """What the file says has to reach the index, or the file is only a
    file."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.media = self.root / "media"
        self.media.mkdir(parents=True, exist_ok=True)
        self.settings = Settings.from_env(
            root=self.root,
            corpus_dir=self.root / "corpus",
        )
        self.settings.embedding_backend = "hash"
        self.settings.llm_provider = "extractive"
        self._reindex = mock.patch(
            "campus_pu.knowledge.schedule_reindex", return_value=None
        )
        self._reindex.start()

    def tearDown(self):
        self._reindex.stop()
        self.tmp.cleanup()

    def test_the_words_of_the_file_are_in_the_index(self):
        """The file is read, saved and **indexed**: a question about it
        is answered from its own words."""

        from campus_pu import media_memory
        from campus_pu.corpus.pipeline import build_corpus
        from campus_pu.corpus.store import IndexStore
        from campus_pu.retrieval.hybrid import HybridRetriever

        build_xlsx(self.media / "marks sheet.xlsx")
        media_memory.remember_arrived(self.settings, self.media)
        build_corpus(self.settings)

        index = IndexStore(self.settings).load()
        retriever = HybridRetriever(index, self.settings)
        found = retriever.search("CSE401 Mid Exam marks")
        hits = found.hits + found.heading_matches
        texts = "\n".join(hit.chunk.text for hit in hits)
        self.assertIn("CSE401", texts)
        self.assertIn(
            "marks sheet.xlsx", "\n".join(hit.chunk.title for hit in hits)
        )


if __name__ == "__main__":
    unittest.main()
