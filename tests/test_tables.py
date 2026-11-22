"""A table must be read as a table.

The university publishes its fee schedules, its credit distribution and
its programme lists as HTML tables.  Read as plain text, a table is a
run of numbers with no labels -- and an assistant reading a run of
numbers answers with a run of numbers:

    1 -- 5,09,370/-
    2 -- 4,14,900/-

which is what happened, and it was not the model's fault.  The labels
were in the page and the loader threw them away.

These tests are about the table reader: that it keeps the column names,
that it understands a cell that spans several columns, and that it does
not mistake a sub-header for a row of data.
"""

from __future__ import annotations

import unittest

from campus_pu.corpus.loaders import load_document
from campus_pu.corpus.tables import expand_tables, table_rows


def _table(*parts: str) -> str:
    """A table made of the given row markup."""

    return "<table>" + "".join(parts) + "</table>"


class TestSimpleTable(unittest.TestCase):
    def test_the_column_names_are_kept(self):
        html = _table(
            "<tr><th>Program</th><th>Total Fee (BDT)</th></tr>",
            "<tr><td>BSc in CSE</td><td>747,800/-</td></tr>",
            "<tr><td>BSc in EEE</td><td>453,000/-</td></tr>",
        )

        rows = table_rows(html)

        self.assertEqual(len(rows), 2)
        self.assertIn("Program: BSc in CSE", rows[0])
        self.assertIn("Total Fee (BDT): 747,800/-", rows[0])

    def test_each_row_is_its_own_line(self):
        html = _table(
            "<tr><th>Program</th><th>Total Fee (BDT)</th></tr>",
            "<tr><td>BSc in CSE</td><td>747,800/-</td></tr>",
            "<tr><td>BSc in EEE</td><td>453,000/-</td></tr>",
        )

        rows = table_rows(html)

        self.assertNotIn("BSc in EEE", rows[0])


class TestSpanningCells(unittest.TestCase):
    def test_a_header_that_spans_seven_columns_labels_all_seven(self):
        """The fee table: four header cells and one that spans seven."""

        html = _table(
            '<tr><th rowspan="2">Program</th><th rowspan="2">Total Fee (BDT)</th>'
            '<th colspan="3">Merit Scholarship (BDT)</th></tr>'
            "<tr><th>6.00-6.99 10%</th><th>7.00-7.99 15%</th><th>8.00-8.99 25%</th></tr>"
            "<tr><td>BSc in CSE</td><td>747,800/-</td>"
            "<td>684,820</td><td>653,330</td><td>590,350</td></tr>",
        )

        rows = table_rows(html)

        self.assertEqual(len(rows), 1)
        self.assertIn("Program: BSc in CSE", rows[0])
        self.assertIn("Total Fee (BDT): 747,800/-", rows[0])
        self.assertIn("Merit Scholarship (BDT)", rows[0])
        # The band each scholarship applies to must survive.
        self.assertIn("6.00-6.99 10%", rows[0])
        self.assertIn("684,820", rows[0])

    def test_a_sub_header_row_is_not_mistaken_for_data(self):
        html = _table(
            '<tr><th rowspan="2">Program</th><th colspan="2">Merit (BDT)</th></tr>'
            "<tr><th>6.00-6.99 10%</th><th>7.00-7.99 15%</th></tr>"
            "<tr><td>BSc in CSE</td><td>684,820</td><td>653,330</td></tr>",
        )

        rows = table_rows(html)

        self.assertEqual(len(rows), 1, "the sub-header row must not become a row")
        self.assertNotIn("Program: Program", rows[0])


class TestAwkwardTables(unittest.TestCase):
    def test_a_table_with_no_header_is_still_read(self):
        html = _table("<tr><td>BSc in CSE</td><td>747,800/-</td></tr>")

        rows = table_rows(html)

        self.assertEqual(len(rows), 1)
        self.assertIn("BSc in CSE", rows[0])

    def test_entities_are_decoded(self):
        html = _table(
            "<tr><th>Program</th></tr>",
            "<tr><td>MBA (Evening &amp; Weekend)</td></tr>",
        )

        rows = table_rows(html)

        self.assertIn("MBA (Evening & Weekend)", rows[0])
        self.assertNotIn("&amp;", rows[0])

    def test_an_empty_table_yields_nothing(self):
        self.assertEqual(table_rows("<table></table>"), [])


class TestTheLoaderUsesIt(unittest.TestCase):
    def test_a_page_keeps_its_table_labels(self):
        html = (
            "<html><body><h2>Tuition Fees</h2>"
            "<table><tr><th>Program</th><th>Total Fee (BDT)</th></tr>"
            "<tr><td>BSc in CSE</td><td>747,800/-</td></tr></table>"
            "</body></html>"
        )

        expanded = expand_tables(html)

        self.assertIn("Program: BSc in CSE", expanded)
        self.assertIn("Total Fee (BDT): 747,800/-", expanded)
        self.assertNotIn("<table", expanded)


if __name__ == "__main__":
    unittest.main()
