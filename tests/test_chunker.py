"""The chunker must not lose text, and must not misfile it.

These tests exist because of a defect that cost 36% of the corpus.

The chunker packs paragraphs into chunks and refuses to let a chunk span
a page or section boundary, so that a citation can name the place the
evidence came from.  It used to handle a boundary change by *discarding*
whatever it had accumulated, on the reasoning that the carried-over tail
belonged to the previous location and would be misattributed.  The
discarding was the bug: every paragraph that sat before a section heading
was deleted rather than filed under the heading it came before.  On the
real corpus that was 135,346 characters -- 36.3% of the university's text
-- gone without a word of warning, and the pages that lost the most were
the ones with the most headings: tuition fees (95.8% lost), the BSc
programme (95.3%), the weekend programme (95.1%).

The second half of the file tests the other half of the same promise:
a fragment too small to stand alone may be folded into a neighbouring
chunk, but never into one that sits somewhere else.
"""

from __future__ import annotations

import unittest

from campus_pu.corpus.chunker import chunk_document
from campus_pu.corpus.loaders import Page
from campus_pu.corpus.models import Document


def _document(source_type: str = "html") -> Document:
    return Document(
        doc_id="probe",
        title="Probe",
        path="probe.html",
        source_type=source_type,
    )


class TestTheNameOfTheStudentsOwnDocument(unittest.TestCase):
    """A document the student named has to be findable by that name.

    The index holds the words of the text of each passage.  The words a
    student used for their own file -- "LAB Exam routine" -- are in its
    title, and a question that uses them has to find the document and
    not just the heading of its first page.
    """

    def _document(self, authority: str, title: str) -> Document:
        return Document(
            doc_id="lab",
            title=title,
            path="lab.pdf",
            source_type="pdf",
            authority=authority,
        )

    def test_the_name_of_the_students_own_document_is_searched_for(self):
        pages = [
            Page(
                text="SL: 1; Course Code: EEE311; Section: 16; Time: 2:15 PM - 3:45 PM",
                section="Table 1",
            )
        ]
        document = self._document("supplied", "LAB Exam routine")

        chunks = chunk_document(document, _loaded(pages))

        self.assertTrue(chunks)
        for token in ("lab", "exam", "routin"):
            self.assertIn(token, chunks[0].tokens, token)

    def test_the_name_of_a_collected_page_is_not(self):
        """The collector chose those names, and they are long and general."""

        pages = [Page(text="Library resources and opening hours.")]
        document = self._document(
            "official", "Curriculum - Department of Electrical & Electronic Engineering"
        )

        chunks = chunk_document(document, _loaded(pages))

        self.assertTrue(chunks)
        for token in ("curriculum", "electrical"):
            self.assertNotIn(token, chunks[0].tokens, token)

    def test_the_text_the_model_is_shown_is_not_the_name(self):
        """The name is a label on the document, not part of what it says."""

        pages = [Page(text="SL: 1; Course Code: EEE311; Time: 2:15 PM")]
        document = self._document("supplied", "LAB Exam routine")

        chunks = chunk_document(document, _loaded(pages))

        self.assertNotIn("LAB Exam routine", chunks[0].text)


class TestNothingIsLost(unittest.TestCase):
    def test_every_paragraph_survives_a_section_change(self):
        """The bug: the buffer was dropped when the location changed."""

        pages = [
            Page(text="First section body.", section="One"),
            Page(text="Second section body.", section="Two"),
            Page(text="Third section body.", section="Three"),
        ]

        chunks = chunk_document(_document(), _loaded(pages))

        joined = " ".join(chunk.text for chunk in chunks)
        for expected in ("First section body.", "Second section body.", "Third section body."):
            self.assertIn(expected, joined)

    def test_a_long_document_loses_nothing(self):
        """A realistic page: many sections, each with several paragraphs."""

        pages = []
        for section in range(12):
            for paragraph in range(4):
                pages.append(
                    Page(
                        text=f"Section {section} paragraph {paragraph} carries a distinct fact.",
                        section=f"Section {section}",
                    )
                )

        chunks = chunk_document(_document(), _loaded(pages))
        joined = " ".join(chunk.text for chunk in chunks)

        for section in range(12):
            for paragraph in range(4):
                self.assertIn(
                    f"Section {section} paragraph {paragraph}",
                    joined,
                    f"paragraph {paragraph} of section {section} was lost",
                )

    def test_the_characters_of_the_document_are_all_in_the_chunks(self):
        pages = [
            Page(text="Alpha content that must survive the packing.", section="A"),
            Page(text="Beta content that must survive the packing too.", section="B"),
            Page(text="Gamma content, likewise.", section="C"),
        ]

        chunks = chunk_document(_document(), _loaded(pages))
        joined = " ".join(chunk.text for chunk in chunks)

        for page in pages:
            for word in page.text.split():
                self.assertIn(word, joined)


class TestChunksAreFiledCorrectly(unittest.TestCase):
    def test_a_chunk_is_not_filed_under_a_section_it_is_not_in(self):
        """The other half: folding must not cross a location."""

        pages = [
            Page(text="A long first section that comfortably exceeds the minimum chunk size on its own.", section="First"),
            Page(text="tiny", section="Second"),
        ]

        chunks = chunk_document(_document(), _loaded(pages))
        by_section = {chunk.section: chunk.text for chunk in chunks}

        self.assertIn("Second", by_section)
        self.assertNotIn("tiny", by_section.get("First", ""))

    def test_each_chunk_names_the_section_its_text_came_from(self):
        pages = [
            Page(text="Content belonging to Alpha alone.", section="Alpha"),
            Page(text="Content belonging to Beta alone.", section="Beta"),
        ]

        chunks = chunk_document(_document(), _loaded(pages))

        for chunk in chunks:
            if "Alpha" in chunk.text:
                self.assertEqual(chunk.section, "Alpha")
            if "Beta" in chunk.text:
                self.assertEqual(chunk.section, "Beta")

    def test_a_small_fragment_joins_a_neighbour_in_the_same_section(self):
        pages = [
            Page(text="A first paragraph long enough to stand as a chunk on its own here.", section="Same"),
            Page(text="and a short tail", section="Same"),
        ]

        chunks = chunk_document(_document(), _loaded(pages))

        self.assertEqual(len(chunks), 1)
        self.assertIn("short tail", chunks[0].text)


class TestARowIsNeverCutInHalf(unittest.TestCase):
    """The overlap must not cut a row of a table in half.

    The passages of an exam routine are quoted verbatim in the answer,
    and a row cut in half is quoted as "26 Friday; Course Code: CSE401;
    Sec.: 19" -- the date and the row number gone, and the student told
    something wrong with the right fields in it.
    """

    def _rows(self, count: int) -> list[Page]:
        return [
            Page(
                text=(
                    f"No.: {number}; Date: 18 January 27 Monday; Course Code: CSE401; "
                    f"Sec.: 19; Time: 10:30 AM - 12:30 PM; Room: 215; "
                    f"Invigilator: asifiqbal, hossainmiah; Course Teacher: asifiqbal"
                ),
                section="Table 1",
            )
            for number in range(1, count + 1)
        ]

    def test_every_chunk_starts_at_the_beginning_of_a_row(self):
        chunks = chunk_document(_document(), _loaded(self._rows(12)))

        self.assertGreater(len(chunks), 1)
        for chunk in chunks:
            self.assertTrue(
                chunk.text.lstrip().startswith("No.:"),
                f"a chunk starts inside a row: {chunk.text[:80]!r}",
            )

    def test_no_row_loses_its_date(self):
        chunks = chunk_document(_document(), _loaded(self._rows(12)))

        for chunk in chunks:
            for block in chunk.text.split("\n\n"):
                if "Course Code" not in block:
                    continue
                self.assertIn(
                    "Date: 18 January 27 Monday",
                    block,
                    f"a row lost its date: {block[:80]!r}",
                )


def _loaded(pages: list[Page]):
    from campus_pu.corpus.loaders import LoadedDocument

    return LoadedDocument(
        text="\n\n".join(page.text for page in pages),
        pages=pages,
        title="Probe",
        source_type="html",
    )


if __name__ == "__main__":
    unittest.main()
