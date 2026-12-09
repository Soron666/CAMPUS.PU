"""Which schedule the answer comes from: the laboratory one or the written one.

The university publishes two exam schedules for the CSE weekend programme
and the student uploaded both of them:

* the laboratory schedule -- its header says "LAB. FINAL Examination
  Schedule (Fall 2026) CSE Weekend" and its rows are on 27 November;
* the written (theory) schedule -- its header says "FINAL Examination
  Schedule (CSE Weekend) Fall 2026" and its rows are in December.

The two say almost the same words, so a question about the theory
examination matched both, and the model was handed the laboratory rows
as well: it answered "when is my final exam" with the 27 November date,
the laboratory room and the laboratory teacher.  The document was there
-- it was simply the other schedule.

Three things are tested here:

* the corpus tells the two apart by its own header (the word LAB);
* the name a document is called by is the one its own words agree with;
* a question that names a kind of schedule is answered from that kind.
"""

from __future__ import annotations

import unittest

from campus_pu.config import Settings
from campus_pu.corpus.models import Chunk, Document
from campus_pu.corpus.naming import best_name, name_score
from campus_pu.corpus.store import CorpusIndex
from campus_pu.grounding.answerer import GroundedAssistant
from campus_pu.kinds import FINAL, LAB, document_kind, question_kind
from campus_pu.llm.provider import LLMProvider, LLMResult
from campus_pu.retrieval.hybrid import HybridRetriever
from campus_pu.textproc import content_tokens


class RecordingProvider(LLMProvider):
    """A provider that remembers the prompt it was given."""

    name = "recording"

    def __init__(self, text: str = "Your theory final is on 18 January 27, 10:30 AM. [S1]"):
        super().__init__("recording-1")
        self.text = text
        self.prompts: list[str] = []

    def generate(self, prompt, *, system="", temperature=0.1, max_tokens=900):
        self.prompts.append(prompt)
        return LLMResult(text=self.text, ok=True, provider=self.name, model=self.model)


LAB_HEADER = (
    "Presidency University\n"
    "LAB. FINAL Examination Schedule (Fall 2026)\n"
    "CSE Weekend\n\n"
    "SL: 3; Date: 19 January 27 Tuesday; Course Code: CSE402; Section: 19; "
    "Time: 8:00 AM - 9:30 AM; Total Students: 23; Room: 512; "
    "Course Teacher: rasedulislam"
)

FINAL_HEADER = (
    "Presidency University\n"
    "FINAL Examination Schedule (CSE Weekend) Fall 2026\n"
    "10:30 AM\n12:30 PM\n18 January 27\nFriday\n\n"
    "No.: 38; Date: 18 January 27 Monday; Course Code: CSE401; Sec.: 19; "
    "Time: 10:30 AM - 12:30 PM; Adv. Std.: 23; Room: 215; "
    "Invigilator: asifiqbal, hossainmiah; Course Teacher: asifiqbal"
)


def _chunk(chunk_id: str, doc_id: str, title: str, text: str) -> Chunk:
    return Chunk(
        chunk_id=chunk_id,
        doc_id=doc_id,
        title=title,
        text=text,
        ordinal=0,
        page=1,
        section=None,
        tokens=content_tokens(text) + content_tokens(title),
    )


def schedule_index() -> CorpusIndex:
    """The two schedules, under the names the student gave them."""

    lab = _chunk(
        "lab#0000",
        "lab",
        "LAB Exam routine cse",
        LAB_HEADER,
    )
    final = _chunk(
        "final#0000",
        "final",
        "LAB Exam routine CSE",
        FINAL_HEADER
        + "\n\n**Also filed as:** Final Exam routine; "
        "CSE Weekend FINAL Schedule - Fall 2026 (theory)",
    )
    documents = [
        Document(doc_id="lab", title="LAB Exam routine cse", path="lab", page_count=1),
        Document(
            doc_id="final",
            title="LAB Exam routine CSE",
            path="final",
            page_count=2,
            alt_titles=[
                "Final Exam routine",
                "CSE Weekend FINAL Schedule - Fall 2026 (theory)",
            ],
        ),
    ]
    return CorpusIndex(documents=documents, chunks=[lab, final], embeddings=None, manifest={})


def _assistant(provider: RecordingProvider) -> GroundedAssistant:
    settings = Settings.from_env()
    settings.refuse_threshold = 0.0
    settings.refuse_min_lexical = 0.0
    index = schedule_index()
    return GroundedAssistant(HybridRetriever(index, settings), provider, settings)


class TestTheKindOfSchedule(unittest.TestCase):
    def test_the_header_says_which_schedule_it_is(self):
        """The corpus makes the distinction itself, in its own header."""

        self.assertEqual(document_kind(LAB_HEADER), LAB)
        self.assertEqual(document_kind(FINAL_HEADER), FINAL)

    def test_a_document_that_is_not_a_schedule_declares_no_kind(self):
        self.assertIsNone(document_kind("Presidency University\nAdmissions\nApply now"))
        self.assertIsNone(document_kind(""))

    def test_the_question_names_the_kind(self):
        self.assertEqual(question_kind("my theory exam schedule"), FINAL)
        self.assertEqual(question_kind("theory final"), FINAL)
        self.assertEqual(question_kind("when is my final exam"), FINAL)
        self.assertEqual(question_kind("lab exam routine"), LAB)

    def test_a_question_that_names_no_kind_names_no_kind(self):
        """A course called "Theory of Computation" is not a kind of exam."""

        self.assertIsNone(question_kind("what is the syllabus of Theory of Computation?"))
        self.assertIsNone(question_kind("how much is the exam fee?"))
        self.assertIsNone(
            question_kind("the difference between the lab and the theory exam")
        )


class TestTheNameTheDocumentAgreesWith(unittest.TestCase):
    def test_the_name_that_matches_the_header_wins(self):
        """The written schedule is called by the name its header agrees with."""

        header = FINAL_HEADER
        self.assertGreater(
            name_score("CSE Weekend FINAL Schedule - Fall 2026 (theory)", header),
            name_score("LAB Exam routine CSE", header),
        )
        self.assertEqual(
            best_name(
                [
                    "LAB Exam routine CSE",
                    "Final Exam routine",
                    "CSE Weekend FINAL Schedule - Fall 2026 (theory)",
                ],
                header,
            ),
            "CSE Weekend FINAL Schedule - Fall 2026 (theory)",
        )

    def test_the_laboratory_schedule_keeps_its_own_name(self):
        self.assertEqual(
            best_name(
                ["LAB Exam routine cse", "CSE Weekend Fall 2026 Lab Schedule"],
                LAB_HEADER,
            ),
            "CSE Weekend Fall 2026 Lab Schedule",
        )


class TestTheAnswerComesFromTheRightSchedule(unittest.TestCase):
    def test_a_theory_question_is_not_answered_with_the_laboratory_rows(self):
        provider = RecordingProvider()
        assistant = _assistant(provider)
        assistant.ask("my theory exam schedule")

        self.assertTrue(provider.prompts, "the model must have been called")
        prompt = provider.prompts[0]
        self.assertIn("18 January 27", prompt)
        self.assertNotIn(
            "19 January 27",
            prompt,
            "the laboratory rows must not be the evidence for a theory question",
        )

    def test_a_laboratory_question_is_not_answered_with_the_written_rows(self):
        provider = RecordingProvider()
        assistant = _assistant(provider)
        assistant.ask("my lab exam routine")

        prompt = provider.prompts[0]
        self.assertIn("19 January 27", prompt)
        self.assertNotIn("18 January 27", prompt)

    def test_a_question_that_names_no_kind_still_finds_both(self):
        """Nothing is decided for a question that does not ask."""

        settings = Settings.from_env()
        settings.refuse_threshold = 0.0
        settings.refuse_min_lexical = 0.0
        retriever = HybridRetriever(schedule_index(), settings)
        result = retriever.search("the exam schedule for CSE weekend")

        documents = {hit.chunk.doc_id for hit in result.hits}
        self.assertEqual(documents, {"lab", "final"})


if __name__ == "__main__":
    unittest.main()
