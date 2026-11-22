"""Reading the formats a student actually hands over.

The `add` command promises to take a PDF, a Word file, a spreadsheet or a
web page.  It used to accept a Word file and then quietly ignore it,
because the corpus builder only knew about PDFs, text and HTML: the file
was copied into the corpus, the index never mentioned it, and the student
had no way of telling that apart from a document that was read and found
empty.

These tests cover the formats that can be read without installing
anything (a ``.docx`` is a zip of XML and a ``.csv`` is text), and they
cover the refusal of the formats that cannot.
"""

from __future__ import annotations

import csv
import unittest
import zipfile
from pathlib import Path
from tempfile import TemporaryDirectory

from campus_pu.corpus.chunker import chunk_document
from campus_pu.corpus.loaders import load_document
from campus_pu.corpus.models import Document
from campus_pu.corpus.pipeline import SUPPORTED_SUFFIXES
from campus_pu.knowledge import add_document


class _DocxBuilder:
    """Writes a small Word document without needing python-docx."""

    BODY = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        "<w:body>"
        '<w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr>'
        "<w:r><w:t>CSE 322 Software Engineering</w:t></w:r></w:p>"
        '<w:p><w:r><w:t>This course covers the software development life cycle.</w:t></w:r></w:p>'
        '<w:p><w:pPr><w:pStyle w:val="Heading2"/></w:pPr>'
        "<w:r><w:t>Course Outline</w:t></w:r></w:p>"
        '<w:p><w:r><w:t>Week 1: Introduction to SDLC.</w:t></w:r></w:p>'
        "<w:tbl>"
        "<w:tr><w:tc><w:p><w:r><w:t>Week</w:t></w:r></w:p></w:tc>"
        "<w:tc><w:p><w:r><w:t>Topic</w:t></w:r></w:p></w:tc>"
        "<w:tc><w:p><w:r><w:t>Marks</w:t></w:r></w:p></w:tc></w:tr>"
        "<w:tr><w:tc><w:p><w:r><w:t>1</w:t></w:r></w:p></w:tc>"
        "<w:tc><w:p><w:r><w:t>Introduction to SDLC</w:t></w:r></w:p></w:tc>"
        "<w:tc><w:p><w:r><w:t>10</w:t></w:r></w:p></w:tc></w:tr>"
        "</w:tbl>"
        "</w:body></w:document>"
    )

    @staticmethod
    def write(path: Path) -> None:
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr("word/document.xml", _DocxBuilder.BODY)
            archive.writestr("[Content_Types].xml", "<Types/>")


class TestDocx(unittest.TestCase):
    def setUp(self):
        self._tmp = TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.path = self.root / "cse322.docx"
        _DocxBuilder.write(self.path)

    def tearDown(self):
        self._tmp.cleanup()

    def test_headings_become_sections(self):
        loaded = load_document(self.path)

        sections = [page.section for page in loaded.pages]
        self.assertIn("CSE 322 Software Engineering", sections)
        self.assertIn("Course Outline", sections)

    def test_the_table_becomes_readable_records(self):
        loaded = load_document(self.path)
        joined = " ".join(page.text for page in loaded.pages)

        self.assertIn("Topic: Introduction to SDLC", joined)
        self.assertIn("Marks: 10", joined)

    def test_it_chunks(self):
        loaded = load_document(self.path)
        document = Document(doc_id="d", title="CSE 322", path=str(self.path), source_type="docx")

        chunks = chunk_document(document, loaded)

        self.assertTrue(chunks)
        self.assertTrue(any("SDLC" in chunk.text for chunk in chunks))


class TestCsv(unittest.TestCase):
    def setUp(self):
        self._tmp = TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.path = self.root / "course-list.csv"
        with self.path.open("w", encoding="utf-8", newline="") as handle:
            csv.writer(handle).writerows(
                [
                    ("Course Code", "Course Name", "Credits"),
                    ("CSE-322", "Software Engineering", "3"),
                    ("CSE-441", "Artificial Intelligence", "4"),
                ]
            )

    def tearDown(self):
        self._tmp.cleanup()

    def test_each_record_becomes_a_labelled_block(self):
        loaded = load_document(self.path)
        joined = " ".join(page.text for page in loaded.pages)

        self.assertIn("Course Code: CSE-322", joined)
        self.assertIn("Course Name: Software Engineering", joined)
        self.assertIn("Credits: 3", joined)

    def test_the_header_row_is_not_a_record(self):
        loaded = load_document(self.path)

        self.assertEqual(len(loaded.pages), 2)
        self.assertNotIn("Course Code: Course Code", " ".join(p.text for p in loaded.pages))

    def test_a_table_without_a_header_still_reads(self):
        plain = self.root / "plain.csv"
        plain.write_text("Alpha, Beta\nGamma, Delta\n", encoding="utf-8")

        loaded = load_document(plain)
        joined = " ".join(page.text for page in loaded.pages)

        self.assertIn("Alpha", joined)
        self.assertIn("Gamma", joined)


class TestRefusingWhatCannotBeRead(unittest.TestCase):
    def setUp(self):
        self._tmp = TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_an_unsupported_format_is_refused_rather_than_silently_dropped(self):
        source = self.root / "notes.doc"
        source.write_text("some text", encoding="utf-8")

        with self.assertRaises(ValueError) as caught:
            add_document(None, source, title="Notes")

        self.assertIn(".doc", str(caught.exception))

    def test_the_supported_formats_include_the_office_ones(self):
        self.assertIn(".docx", SUPPORTED_SUFFIXES)
        self.assertIn(".csv", SUPPORTED_SUFFIXES)


if __name__ == "__main__":
    unittest.main()
