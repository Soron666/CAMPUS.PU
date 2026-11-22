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
