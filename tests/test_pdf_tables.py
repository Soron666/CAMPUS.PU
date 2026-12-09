"""A table in a PDF has to be read as a table.

The university's exam routine is a ruled grid: a course code, a time, a
room, a teacher.  Read as prose -- which is all the loader used to do --
it comes out as "1 CSE207 15 8:00 AM 31 510 rakibuddin", with the time
of the next row on a line of its own and no way to tell whose time it
is.  A question about one course cannot be answered from that, and the
answerer was right to refuse it.

So the table is read as a table: the merged cells are resolved, and each
row is written with the column names beside the values.

The suite has no PDF generator and no PDF fixture, so the PDF used here
is written by hand.  It is a real PDF with real ruling lines, read by
the real reader.
"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from campus_pu.corpus.loaders import _pdf_table_blocks, load_document


def _build_pdf(content: str) -> bytes:
    """Assemble a one-page PDF around a content stream."""

    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length "
        + str(len(content)).encode()
        + b" >>\nstream\n"
        + content.encode("ascii")
        + b"\nendstream",
    ]

    out = bytearray(b"%PDF-1.4\n")
    offsets: list[int] = []
    for index, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{index} 0 obj\n".encode() + body + b"\nendobj\n"

    startxref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n".encode()
    out += b"0000000000 65535 f \n"
    for offset in offsets:
        out += f"{offset:010d} 00000 n \n".encode()
    out += (
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
        f"startxref\n{startxref}\n%%EOF\n"
    ).encode()
    return bytes(out)


def _text(x: float, y: float, value: str) -> str:
    return f"BT /F1 11 Tf {x} {y} Td ({value}) Tj ET"


def _ruled_pdf() -> bytes:
    """A page with two lines of prose and a ruled grid of three columns."""

    lines = [
        "0.75 w",
        # the grid: three columns, three rows
        "50 640 m 500 640 l S",
        "50 660 m 500 660 l S",
        "50 680 m 500 680 l S",
        "50 700 m 500 700 l S",
        "50 640 m 50 700 l S",
        "200 640 m 200 700 l S",
        "350 640 m 350 700 l S",
        "500 640 m 500 700 l S",
        _text(60, 760, "Presidency University"),
        _text(60, 740, "LAB. FINAL Examination Schedule"),
        _text(55, 688, "Course Code"),
        _text(205, 688, "Time"),
        _text(355, 688, "Room"),
        _text(55, 668, "CSE207"),
        _text(205, 668, "8:00 AM"),
        _text(355, 668, "307"),
        _text(55, 648, "EEE311"),
        _text(205, 648, "9:30 AM"),
        _text(355, 648, "404"),
    ]
    return _build_pdf("\n".join(lines))


#: The grid of the real LAB routine, as pdfplumber reads it: a heading
#: row, a date cell that spans every row of the table, and a time
#: column whose cells hold one time each for the first six courses and
#: a slot for the three that run in parallel.
LAB_GRID = [
    ["SL", "Date", "Course\nCode", "Section", "Time", "Total\nStudents", "Room", "Course\nTeacher", "Signature"],
    ["1", "19 January 27\nTuesday", "CSE207", "15", "8:00 AM\n9:30 AM", "31", "307", "rakibuddin", ""],
    ["2", None, "EEE311", "15", None, "30", "404", "sharminakter", ""],
    ["1", None, "EEE323", "15", "9:35 AM\n11:05 AM", "47", "307", "mostakim", ""],
    ["2", None, "CSE111", "15", None, "18", "404", "sharminakter", ""],
    ["1", None, "EEE207", "15", "11:10 AM\n12:40 PM", "20", "404", "tanvirahmmed", ""],
    ["2", None, "CSE322", "15", None, "45", "307", "mostakim", ""],
    ["1", None, "EEE311", "16", "2:15 PM\n3:45 PM", "27", "404", "rakibuddin", ""],
    ["2", None, "EEE312", "15", None, "48", "307", "mostakim", ""],
    ["3", None, "CHE103", "15", None, "7", "303", "jasminakter", ""],
]


class TestPdfTables(unittest.TestCase):
    def test_a_ruled_table_is_read_as_rows(self):
        """The rows come out with their column names beside the values."""

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "routine.pdf"
            path.write_bytes(_ruled_pdf())

            loaded = load_document(path)

        rows = [page.text for page in loaded.pages if page.section]
        self.assertEqual(len(rows), 2, rows)
        self.assertIn("Course Code: CSE207", rows[0])
        self.assertIn("Time: 8:00 AM", rows[0])
        self.assertIn("Room: 307", rows[0])
        self.assertIn("Course Code: EEE311", rows[1])
        self.assertIn("Time: 9:30 AM", rows[1])

    def test_the_prose_is_not_read_as_rows(self):
        """The heading of the page is prose, and stays prose."""

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "routine.pdf"
            path.write_bytes(_ruled_pdf())

            loaded = load_document(path)

        prose = [page.text for page in loaded.pages if not page.section]
        self.assertEqual(len(prose), 1, prose)
        self.assertIn("Presidency University", prose[0])
        self.assertIn("LAB. FINAL Examination Schedule", prose[0])
        # The table's own text must not be repeated in the prose.
        self.assertNotIn("CSE207", prose[0])

    def test_the_rows_of_one_table_share_a_section(self):
        """They belong together, so the citation names the table."""

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "routine.pdf"
            path.write_bytes(_ruled_pdf())

            loaded = load_document(path)

        sections = {page.section for page in loaded.pages if page.section}
        self.assertEqual(sections, {"Table 1"})

    def test_a_merged_cell_is_carried_over_the_rows_it_spans(self):
        """A date written once down the side of the table is on every row."""

        grid = [
            ["Date", "Course", "Room"],
            ["19 January 27\nTuesday", "CSE207", "307"],
            [None, "EEE311", "404"],
        ]
        blocks = _pdf_table_blocks(grid)

        self.assertEqual(len(blocks), 2, blocks)
        self.assertIn("Date: 19 January 27 Tuesday", blocks[0])
        self.assertIn("Date: 19 January 27 Tuesday", blocks[1])
        self.assertIn("Course: EEE311", blocks[1])

    def test_a_time_cell_with_one_line_per_row_gives_each_row_its_time(self):
        """Two rows, two times: each row keeps its own."""

        grid = [
            ["Course", "Time"],
            ["CSE207", "8:00 AM\n9:30 AM"],
            ["EEE311", None],
        ]
        blocks = _pdf_table_blocks(grid)

        self.assertIn("Time: 8:00 AM", blocks[0])
        self.assertIn("Time: 9:30 AM", blocks[1])

    def test_a_slot_over_several_rows_is_a_range(self):
        """Three courses in one slot: the slot belongs to all three."""

        grid = [
            ["Course", "Time"],
            ["EEE311", "2:15 PM\n3:45 PM"],
            ["EEE312", None],
            ["CHE103", None],
        ]
        blocks = _pdf_table_blocks(grid)

        self.assertEqual(len(blocks), 3, blocks)
        for block in blocks:
            self.assertIn("Time: 2:15 PM - 3:45 PM", block)

    def test_the_real_routine_is_read_row_by_row(self):
        """The grid of the LAB routine, row by row."""

        blocks = _pdf_table_blocks(LAB_GRID)

        self.assertEqual(len(blocks), 9, blocks)

        first = blocks[0]
        self.assertIn("Course Code: CSE207", first)
        self.assertIn("Time: 8:00 AM", first)
        self.assertIn("Room: 307", first)
        self.assertIn("Course Teacher: rakibuddin", first)
        self.assertIn("Total Students: 31", first)

        second = blocks[1]
        self.assertIn("Course Code: EEE311", second)
        self.assertIn("Time: 9:30 AM", second)
        self.assertIn("Section: 15", second)

        # The three courses of the afternoon run in one slot.
        self.assertIn("Time: 2:15 PM - 3:45 PM", blocks[6])
        self.assertIn("Time: 2:15 PM - 3:45 PM", blocks[7])
        self.assertIn("Time: 2:15 PM - 3:45 PM", blocks[8])

        # Every row carries the date, which is written once down the side.
        for block in blocks:
            self.assertIn("Date: 19 January 27 Tuesday", block)

    def test_a_table_with_no_heading_is_written_as_it_stands(self):
        grid = [["CSE207", "8:00 AM", "307"], ["EEE311", "9:30 AM", "404"]]
        blocks = _pdf_table_blocks(grid)

        self.assertEqual(len(blocks), 2, blocks)
        self.assertIn("CSE207", blocks[0])
        self.assertIn("307", blocks[0])


if __name__ == "__main__":
    unittest.main()
