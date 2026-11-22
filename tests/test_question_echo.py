"""The fallback answerer must not quote the question back.

The extractive provider is the answerer of last resort: when no model is
running it is what answers the student, and it is also the oracle the
test suite judges the rest of the system against.  It picks the sentence
in the passages that matches the question best.

A passage often contains the question it answers -- a FAQ heading, or the
"question" line of a correction a student supplied.  Such a sentence
matches the question *perfectly*, so it wins every comparison, and the
student gets their own question read back to them instead of an answer.

The fix is to recognise the echo: a sentence that asks something and adds
nothing the question did not already say.  It is skipped in favour of a
sentence that carries information, and it is only used if the passage
offers nothing else.
"""

from __future__ import annotations

import unittest

from campus_pu.llm.provider import ExtractiveProvider


def _prompt(question: str, body: str) -> str:
    return f"SOURCES:\n[S1]\n{body}\n\nEND SOURCES\n\nQUESTION:\n{question}"


class TestQuestionEcho(unittest.TestCase):
    def setUp(self):
        self.provider = ExtractiveProvider()

    def test_a_faq_heading_is_not_quoted_back(self):
        """A heading that asks the question must not be the quoted answer.

        The answer below restates the question's terms, which the
        fallback requires before it will quote a sentence at all: it
        quotes only sentences that share the question's specific terms,
        so a passage that answers a different question is never passed
        off as an answer.  That rule is unchanged here -- what is being
        tested is that the *heading* loses to the sentence that answers
        it.
        """

        result = self.provider.generate(
            _prompt(
                "What documents are needed at the time of admission?",
                "What documents are needed at the time of admission? "
                "The documents needed at the time of admission are "
                "photocopies of the SSC and HSC transcripts and certificates, "
                "two passport-size photographs and the filled admission form.",
            )
        )

        self.assertIn("transcripts", result.text)
        self.assertNotIn("What documents are needed at the time of admission?", result.text)

    def test_a_question_line_does_not_hide_the_answer_behind_it(self):
        result = self.provider.generate(
            _prompt(
                "What is the CSE lab code?",
                "What is the CSE lab code? CSE-LAB-441.",
            )
        )

        self.assertIn("CSE-LAB-441", result.text)

    def test_a_plain_statement_is_still_quotable(self):
        """'Our vision' answers a question even though it adds one word."""

        result = self.provider.generate(
            _prompt(
                "What is the vision of Presidency University?",
                "The vision of Presidency University is to be a centre of "
                "excellence in teaching and research.",
            )
        )

        self.assertIn("vision", result.text.lower())

    def test_a_passage_with_nothing_else_still_answers(self):
        """The echo is a last resort, not a blanket ban."""

        result = self.provider.generate(
            _prompt("What is the CSE lab code?", "What is the CSE lab code?")
        )

        self.assertIn("CSE lab code", result.text)


if __name__ == "__main__":
    unittest.main()
