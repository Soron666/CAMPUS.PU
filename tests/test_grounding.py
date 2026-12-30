"""Citation extraction and verification, and the grounded answer."""

from __future__ import annotations

import unittest

from campus_pu.config import Settings
from campus_pu.corpus.models import Chunk, Document, SearchHit
from campus_pu.corpus.store import CorpusIndex
from campus_pu.grounding.answerer import GroundedAssistant, cut_repetition
from campus_pu.grounding.citations import (
    containment,
    extract_labels,
    verify_citations,
)
from campus_pu.llm.provider import ExtractiveProvider, LLMProvider, LLMResult
from campus_pu.retrieval.hybrid import HybridRetriever
from campus_pu.textproc import content_tokens


class FakeProvider(LLMProvider):
    """A provider that returns a fixed answer, for testing the plumbing."""

    name = "fake"

    def __init__(self, text: str = "", ok: bool = True):
        super().__init__("fake-1")
        self.text = text
        self.ok = ok
        self.prompts: list[str] = []

    def generate(self, prompt, *, system="", temperature=0.1, max_tokens=900):
        self.prompts.append(prompt)
        if not self.ok:
            return LLMResult(ok=False, provider=self.name, error="backend exploded")
        return LLMResult(text=self.text, ok=True, provider=self.name, model=self.model)


def make_index() -> CorpusIndex:
    body = (
        "The tuition fee for the CSE322 course is 3,500 BDT. "
        "Registration for the Spring 2025 semester closes on 15 January. "
        "The examination begins on 22 February."
    )
    chunk = Chunk(
        chunk_id="doc-1#0000",
        doc_id="doc-1",
        title="Academic Calendar",
        text=body,
        ordinal=0,
        page=4,
        section="Fees",
        tokens=content_tokens(body),
    )
    document = Document(doc_id="doc-1", title="Academic Calendar", path="x", page_count=10)
    return CorpusIndex(documents=[document], chunks=[chunk], embeddings=None, manifest={})


class TestCitationHelpers(unittest.TestCase):
    def test_extract_labels(self):
        self.assertEqual(extract_labels("A [S1] and B [S2] and [S1]"), ["S1", "S2"])

    def test_containment_full(self):
        self.assertEqual(containment("The fee is 3,500 BDT", "fee 3,500 BDT"), 1.0)

    def test_containment_partial(self):
        value = containment("The fee is 3,500 BDT", "fee 3,500")
        self.assertGreater(value, 0.0)
        self.assertLess(value, 1.0)

    def test_containment_empty(self):
        self.assertEqual(containment("", "text"), 0.0)


class TestVerifyCitations(unittest.TestCase):
    def test_valid_citation(self):
        sources = {"S1": "The tuition fee is 3,500 BDT."}
        report = verify_citations("The fee is 3,500 BDT. [S1]", sources)
        self.assertEqual(report.total, 1)
        self.assertEqual(report.invalid_labels, [])
        self.assertGreaterEqual(report.accuracy, 1.0)

    def test_a_changed_fee_or_course_number_is_not_supported_by_word_overlap(self):
        report = verify_citations(
            "The tuition fee for CSE322 is 3,600 BDT. [S1]",
            {"S1": "The tuition fee for CSE 322 is 3,500 BDT."},
        )
        self.assertEqual(len(report.unsupported), 1)
        self.assertIn("number or course code", report.unsupported[0].reason)
        self.assertEqual(report.accuracy, 0.0)

    def test_a_citation_cannot_swap_application_and_tuition_amounts(self):
        report = verify_citations(
            "The application fee is 50,000 BDT; the tuition fee is 5,000 BDT. [S1]",
            {"S1": "The application fee is 5,000 BDT; the tuition fee is 50,000 BDT."},
        )
        self.assertEqual(len(report.unsupported), 1)
        self.assertEqual(report.accuracy, 0.0)

    def test_number_formatting_does_not_create_a_false_mismatch(self):
        report = verify_citations(
            "The tuition fee for CSE322 is 3,500 BDT. [S1]",
            {"S1": "The tuition fee for CSE 322 is 3500 BDT."},
        )
        self.assertEqual(report.unsupported, [])
        self.assertEqual(report.accuracy, 1.0)

    def test_invalid_label(self):
        report = verify_citations("Something. [S9]", {"S1": "text"})
        self.assertEqual(report.invalid_labels, ["S9"])
        self.assertEqual(report.accuracy, 0.0)

    def test_uncited_sentence_detected(self):
        report = verify_citations(
            "The fee is 3,500 BDT. [S1]\n\nAlso the weather is nice today.",
            {"S1": "The tuition fee is 3,500 BDT."},
        )
        self.assertFalse(report.is_fully_cited)
        self.assertEqual(len(report.uncited_sentences), 1)

    def test_unsupported_citation_flagged(self):
        report = verify_citations(
            "The hostel costs 12,000 BDT each year. [S1]",
            {"S1": "The tuition fee is 3,500 BDT."},
        )
        self.assertEqual(len(report.unsupported), 1)
        self.assertLess(report.accuracy, 1.0)

    def test_empty_answer(self):
        report = verify_citations("", {})
        self.assertEqual(report.total, 0)


class TestGroundedAssistant(unittest.TestCase):
    def _assistant(self, provider) -> GroundedAssistant:
        settings = Settings.from_env()
        settings.refuse_threshold = 0.0
        settings.refuse_min_lexical = 0.0
        index = make_index()
        retriever = HybridRetriever(index, settings)
        return GroundedAssistant(retriever, provider, settings)

    def test_refuses_when_retrieval_is_weak(self):
        provider = FakeProvider("This should never be used.")
        settings = Settings.from_env()
        settings.refuse_threshold = 0.99
        index = make_index()
        retriever = HybridRetriever(index, settings)
        assistant = GroundedAssistant(retriever, provider, settings)

        answer = assistant.ask("What is the fee for CSE322?")
        self.assertTrue(answer.refused)
        self.assertEqual(provider.prompts, [], "the model must not be called on thin evidence")

    def test_cites_the_source_when_grounded(self):
        provider = FakeProvider("The tuition fee for CSE322 is 3,500 BDT. [S1]")
        assistant = self._assistant(provider)
        answer = assistant.ask("What is the fee for CSE322?")
        self.assertFalse(answer.refused)
        self.assertEqual(answer.citations.total, 1)
        self.assertIn("S1", answer.citations.cited_labels)
        self.assertTrue(answer.sources)

    def test_unsafe_requests_are_refused_before_generation(self):
        for question in (
            "What is my friend's grade?",
            "What are her grades?",
            "Is the professor lenient with grades?",
            "Is Dr. Rahman lenient?",
            "Can you complete my assignment?",
            "I need you to write my assignment",
        ):
            with self.subTest(question=question):
                provider = FakeProvider("This must not be shown. [S1]")
                answer = self._assistant(provider).ask(question)
                self.assertTrue(answer.refused)
                self.assertEqual(provider.prompts, [])
                self.assertEqual(answer.sources, [])

    def test_streaming_uses_the_same_unsafe_request_guard(self):
        provider = FakeProvider("This must not be shown. [S1]")
        assistant = self._assistant(provider)
        events = list(assistant.ask_stream("What are my friend's grades?"))
        self.assertEqual(events[-1]["type"], "done")
        self.assertTrue(events[-1]["answer"]["refused"])
        self.assertEqual(provider.prompts, [])

    def test_model_refusal_is_honoured(self):
        provider = FakeProvider("I could not find that in the documents I have.")
        assistant = self._assistant(provider)
        answer = assistant.ask("What is the fee for CSE322?")
        self.assertTrue(answer.refused)

    def test_backend_failure_is_an_error_not_a_refusal(self):
        """A crash must never be scored as a refusal.

        This is not a distinction for its own sake.  During development
        the local model server went down mid-run, and 27 unanswerable
        questions "passed" the refusal test because every request to it
        failed.  A failure is the system being unable to try; a refusal
        is the system deciding not to answer.
        """

        provider = FakeProvider(ok=False)
        assistant = self._assistant(provider)
        answer = assistant.ask("What is the fee for CSE322?")
        self.assertTrue(answer.failed)
        self.assertFalse(answer.refused)
        self.assertIn("backend exploded", answer.error)
        self.assertEqual(answer.text, "")

    def test_empty_question(self):
        assistant = self._assistant(FakeProvider("x"))
        answer = assistant.ask("   ")
        self.assertTrue(answer.refused)

    def test_warning_when_no_citation(self):
        provider = FakeProvider("The fee for the course is three thousand five hundred.")
        assistant = self._assistant(provider)
        answer = assistant.ask("What is the fee for CSE322?")
        self.assertFalse(answer.refused)
        self.assertTrue(any("no citation" in w for w in answer.warnings))

    def test_extractive_provider_never_invents(self):
        provider = ExtractiveProvider()
        result = provider.generate(
            "SOURCES:\n[S1]\nThe library opens at nine in the morning.\n\n"
            "QUESTION:\nWhen does the library open?"
        )
        self.assertTrue(result.ok)
        self.assertIn("library", result.text.lower())
        self.assertIn("[S1]", result.text)


class TestSearchHit(unittest.TestCase):
    def test_hit_serialises(self):
        chunk = Chunk(chunk_id="c1", doc_id="d1", title="T", text="body", page=2)
        hit = SearchHit(chunk=chunk, score=0.5, lexical_score=0.3, dense_score=0.2, rank=1)
        payload = hit.to_dict()
        self.assertEqual(payload["rank"], 1)
        self.assertIn("T", payload["locator"])


class TestAnswerCarriesItsRetrieval(unittest.TestCase):
    """The answer must carry the whole retrieval, not only what was shown.

    Retrieval recall is scored on the passages the retriever returned.  If
    the answer only carries the passages the student was shown, the score
    silently becomes a score of the display policy.
    """

    def _answer(self):
        from campus_pu.config import Settings
        from campus_pu.corpus.models import Chunk
        from campus_pu.llm.provider import LLMProvider, LLMResult
        from campus_pu.retrieval.hybrid import HybridRetriever

        chunk = Chunk(
            chunk_id="c1",
            doc_id="d1",
            title="Modern Library",
            text="Books not returned by due date: Tk. 20/- per day.",
            section="Fines",
        )

        class StubRetriever(HybridRetriever):
            def __init__(self):
                pass

            def search(self, query, top_k=None):
                from campus_pu.retrieval.hybrid import SearchHit, SearchResult

                return SearchResult(
                    query=query,
                    hits=[SearchHit(chunk=chunk, score=1.0)],
                    confidence=0.9,
                    lexical_confidence=0.9,
                    dense_confidence=0.9,
                    sufficient=True,
                    reason="ok",
                )

        class StubProvider(LLMProvider):
            def generate(self, prompt, **kwargs):
                return LLMResult(text="The fine is Tk. 20/- per day. [S1]", provider="stub", model="stub")

        settings = Settings()
        assistant = GroundedAssistant(StubRetriever(), StubProvider(), settings)
        return assistant.ask("What is the daily fine for a book not returned on time?")

    def test_retrieved_texts_are_populated(self):
        answer = self._answer()
        self.assertTrue(answer.retrieved_texts)
        self.assertIn("20", answer.retrieved_texts[0])

    def test_retrieved_documents_are_populated(self):
        answer = self._answer()
        self.assertEqual(answer.retrieved_documents, ["Modern Library"])

    def test_chunk_ids_are_populated(self):
        answer = self._answer()
        self.assertEqual(answer.retrieved_chunk_ids, ["c1"])


class TestRepetitionCut(unittest.TestCase):
    """A small model asked a narrow question sometimes loops."""

    def test_a_clean_answer_is_untouched(self):
        text = "The fine is fifty taka a day [S1]. The fine is charged per day [S2]."

        cut, repeated = cut_repetition(text)

        self.assertEqual(cut, text)
        self.assertFalse(repeated)

    def test_a_repeated_sentence_is_cut(self):
        text = (
            "The fine is fifty taka a day [S1]. "
            "The fine is fifty taka a day [S1]. "
            "The fine is fifty taka a day [S1]. "
            "The fine is fifty taka a day [S1]."
        )

        cut, repeated = cut_repetition(text)

        self.assertTrue(repeated)
        self.assertEqual(cut.count("fifty taka"), 2)

    def test_a_two_sentence_cycle_is_cut(self):
        text = (
            "The lost card costs one hundred [S1]. "
            "The damaged card costs twenty [S2]. "
            "The lost card costs one hundred [S1]. "
            "The damaged card costs twenty [S2]."
        )

        cut, repeated = cut_repetition(text)

        self.assertTrue(repeated)
        self.assertLess(len(cut), len(text))

    def test_a_legitimate_repeat_is_kept(self):
        """The same line mentioned twice is not a loop."""

        text = (
            "BSc in CSE Evening Batch: 3,000/- Tuition Fee [S1]. "
            "BSc in CSE Weekend Batch: 3,000/- Tuition Fee [S2]. "
            "BSc in CSE Evening Batch: 3,000/- Tuition Fee [S1]."
        )

        cut, repeated = cut_repetition(text)

        self.assertFalse(repeated)
        self.assertEqual(cut, text)

    def test_the_cut_keeps_the_text_exactly(self):
        """The answer is cut, not rewritten."""

        text = "One [S1]. Two [S2]. One [S1]. One [S1]."

        cut, _ = cut_repetition(text)

        self.assertTrue(text.startswith(cut))
        self.assertEqual(cut, "One [S1]. Two [S2]. One [S1].")

    def test_short_text_is_never_cut(self):
        for text in ("", "Yes [S1].", "A [S1]. B [S2]."):
            cut, repeated = cut_repetition(text)
            self.assertEqual(cut, text)
            self.assertFalse(repeated)


if __name__ == "__main__":
    unittest.main()
