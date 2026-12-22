"""An answer that was cut inside a table does not show a half row.

The student reported "the last row is incomplete": an answer whose
table ended mid-row -- the model ran out of tokens inside the row, or
the repetition cut fell inside one -- was shown as it stood, and a row
with its last cells missing reads as a full answer with the columns
dropped.  The student reads a figure out of the wrong column and never
knows.  The half-written row is now removed -- never finished by
guessing -- the removal is reported in the warnings, and a refusal
carries no source list at all, in the model-decline path as well as
the gate.
"""

from __future__ import annotations

import unittest

from campus_pu.grounding.answerer import _trim_incomplete_table


THE_WHOLE_TABLE = (
    "| Term | Course | Grade |\n"
    "| --- | --- | --- |\n"
    "| Spring-24 | CSE403 | A |\n"
    "| Spring-24 | CSE437 | A- |"
)

THE_CUT_TABLE = (
    "Here are your results:\n\n"
    "| Term | Course | Grade |\n"
    "| --- | --- | --- |\n"
    "| Spring-24 | CSE403 | A |\n"
    "| Spring-24 | CSE437"
)

THE_HEADER_ONLY_TABLE = (
    "Here are your results:\n\n"
    "| Term | Course | Grade |\n"
    "| --- | --- | --- |\n"
    "| Spring-24 | CSE437"
)


class TestTheCutTableRow(unittest.TestCase):
    """A half-written row is removed, and a whole table is left alone."""

    def test_a_whole_table_is_untouched(self):
        trimmed, cut = _trim_incomplete_table(THE_WHOLE_TABLE)
        self.assertFalse(cut)
        self.assertEqual(trimmed, THE_WHOLE_TABLE)

    def test_a_half_row_is_removed(self):
        trimmed, cut = _trim_incomplete_table(THE_CUT_TABLE)
        self.assertTrue(cut)
        self.assertIn("| Spring-24 | CSE403 | A |", trimmed)
        self.assertNotIn("CSE437", trimmed)

    def test_a_header_left_with_no_row_goes_with_it(self):
        trimmed, cut = _trim_incomplete_table(THE_HEADER_ONLY_TABLE)
        self.assertTrue(cut)
        self.assertNotIn("| --- |", trimmed)
        self.assertIn("Here are your results:", trimmed)

    def test_a_pipe_that_is_not_a_table_is_left_alone(self):
        text = "the fee is 4,700 | per credit"
        trimmed, cut = _trim_incomplete_table(text)
        self.assertFalse(cut)
        self.assertEqual(trimmed, text)

    def test_text_that_is_only_the_cut_row_stands(self):
        text = "| Spring-24 | CSE437"
        trimmed, cut = _trim_incomplete_table(text)
        self.assertFalse(cut)
        self.assertEqual(trimmed, text)


if __name__ == "__main__":
    unittest.main()
