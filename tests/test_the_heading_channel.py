"""The heading channel: which passage the university filed the answer under.

A heading is a name.  Every department files its fees under "Tuition Fees
& Waiver", so a heading says that a passage is *about* fees -- it does
not say it is about **this** department.  The rule that picks the
heading-matched passage therefore has to answer two questions at once:

* which passage was filed under a heading that matches the question, and
* whether that passage is about the same subject as the question.

The rule used to answer the first question by skipping every passage
that was already in the cut -- on the reasoning that a passage the
fusion had put outside the cut was the one the score had missed.  That
skipped the best passage of all: "What is the tuition fee for CSE?" was
answered with the Business Administration's fee table, because the CSE
table was in the cut and was therefore passed over, and the next
department's table was shown to the model on its own.
"""

from __future__ import annotations

import unittest

from campus_pu.config import Settings
from campus_pu.corpus.models import Chunk, Document
from campus_pu.corpus.store import CorpusIndex
from campus_pu.grounding.answerer import GroundedAssistant
from campus_pu.llm.provider import LLMProvider, LLMResult
from campus_pu.retrieval.hybrid import HybridRetriever
from campus_pu.textproc import content_tokens


class RecordingProvider(LLMProvider):
    """A provider that remembers the prompt it was given.

    The question under test is not "what did the model answer" -- it is
    "which passages was the model shown", so the prompt is the evidence.
    """

    name = "recording"

    def __init__(self, text: str = "The tuition fee for CSE is 7,47,800 BDT. [S1]"):
        super().__init__("recording-1")
        self.text = text
        self.prompts: list[str] = []

    def generate(self, prompt, *, system="", temperature=0.1, max_tokens=900):
        self.prompts.append(prompt)
        return LLMResult(text=self.text, ok=True, provider=self.name, model=self.model)


def _chunk(chunk_id: str, doc_id: str, title: str, text: str) -> Chunk:
    return Chunk(
        chunk_id=chunk_id,
        doc_id=doc_id,
        title=title,
        text=text,
        ordinal=0,
        page=None,
        section="Tuition Fees & Waiver",
        tokens=content_tokens(text),
    )


def fee_index() -> CorpusIndex:
    """Two departments, one heading between them."""

    cse = _chunk(
        "cse#0008",
        "cse",
        "Department of Computer Science & Engineering",
        "Tuition Fees & Waiver Full Details\n\n"
        "Programs: BSc in CSE Day Batch; Credit Hours: 134+6; "
        "Per Credit Fee (BDT): 4,700/-; Total Fee (BDT): 7,47,800/-;",
    )
    bba = _chunk(
        "bba#0014",
        "bba",
        "Department of Business Administration",
        "Tuition Fees & Waiver\n\n"
        "Programs: MBA for BBA Holders Evening & Weekend Batch; "
        "Credit Hours: 36; Per Credit Fee (BDT): 3000; Total Fee (BDT): 139000;",
    )
    documents = [
        Document(doc_id="cse", title="Department of Computer Science & Engineering", path="cse", page_count=89),
        Document(doc_id="bba", title="Department of Business Administration", path="bba", page_count=123),
    ]
    return CorpusIndex(documents=documents, chunks=[cse, bba], embeddings=None, manifest={})


def _assistant(provider: RecordingProvider) -> GroundedAssistant:
    settings = Settings.from_env()
    settings.refuse_threshold = 0.0
    settings.refuse_min_lexical = 0.0
    index = fee_index()
    return GroundedAssistant(HybridRetriever(index, settings), provider, settings)


class TestTheHeadingChannel(unittest.TestCase):
    def test_the_right_departments_table_is_shown(self):
        """The passage about CSE, not the one about another department.

        Both passages are filed under the same heading, so the heading
        cannot tell them apart -- the evidence behind them can.
        """

        provider = RecordingProvider()
        assistant = _assistant(provider)
        answer = assistant.ask("What is the tuition fee for CSE?")

        self.assertFalse(answer.refused)
        self.assertTrue(provider.prompts, "the model must have been called")
        prompt = provider.prompts[0]
        self.assertIn("7,47,800", prompt)
        self.assertNotIn(
            "139000",
            prompt,
            "the Business Administration's table must not be the passage shown",
        )

    def test_the_answer_carries_the_cse_figure(self):
        provider = RecordingProvider(
            "The tuition fee for the BSc in CSE day batch is 7,47,800 BDT. [S1]"
        )
        assistant = _assistant(provider)
        answer = assistant.ask("What is the tuition fee for CSE?")
        self.assertIn("7,47,800", answer.text)

    def test_the_heading_is_told_to_the_model(self):
        """The heading is a hint about where to start, not the answer."""

        provider = RecordingProvider()
        assistant = _assistant(provider)
        assistant.ask("What is the tuition fee for CSE?")
        self.assertIn("Tuition Fees & Waiver", provider.prompts[0])


if __name__ == "__main__":
    unittest.main()
