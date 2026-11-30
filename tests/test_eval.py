"""Benchmark metrics and the runner."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from campus_pu.config import Settings
from campus_pu.eval.benchmark import BenchmarkQuestion, load_benchmark, save_benchmark
from campus_pu.eval.metrics import Metrics, answer_keyword_recall, evidence_contains
from campus_pu.eval.runner import run_benchmark
from campus_pu.grounding.answerer import GroundedAssistant
from campus_pu.corpus.models import Chunk, Document
from campus_pu.corpus.store import CorpusIndex
from campus_pu.llm.provider import LLMProvider, LLMResult
from campus_pu.retrieval.hybrid import HybridRetriever
from campus_pu.textproc import content_tokens


class TestKeywordRecall(unittest.TestCase):
    def test_all_present(self):
        self.assertEqual(answer_keyword_recall("The fee is 3500 BDT", ["3500", "fee"]), 1.0)

    def test_partial(self):
        self.assertEqual(answer_keyword_recall("The fee is 3500 BDT", ["3500", "hostel"]), 0.5)

    def test_none(self):
        self.assertEqual(answer_keyword_recall("The fee is 3500 BDT", ["hostel"]), 0.0)

    def test_empty_keywords(self):
        self.assertEqual(answer_keyword_recall("anything", []), 0.0)

    def test_case_insensitive(self):
        self.assertEqual(answer_keyword_recall("The FEE is 3500", ["fee"]), 1.0)


class TestKeywordNormalisation(unittest.TestCase):
    """Matching must be strict about facts and relaxed about typography."""

    def test_thousands_separator_is_typography(self):
        self.assertEqual(answer_keyword_recall("The package fee is 3,000/-", ["3000"]), 1.0)

    def test_calendar_month_is_spelled_out(self):
        self.assertEqual(answer_keyword_recall("It was 25 August 2026", ["25 Aug, 2026"]), 1.0)

    def test_phone_separator_is_typography(self):
        self.assertEqual(
            answer_keyword_recall("Call +880 1958066784 now", ["1958-066784"]), 1.0
        )

    def test_a_longer_number_does_not_satisfy_a_shorter_one(self):
        # "3000" must not be satisfied by "432,900".
        self.assertEqual(answer_keyword_recall("The fee is 432,900", ["3000"]), 0.0)

    def test_stop_words_are_not_required(self):
        self.assertEqual(
            answer_keyword_recall("Honesty, Integrity and Excellence", ["Honesty and Integrity"]),
            1.0,
        )

    def test_a_single_digit_is_a_fact(self):
        # A lone digit carries no lexical signal, so the retriever ignores
        # it -- but in a fact, "7 departments" *is* the answer.
        self.assertEqual(
            answer_keyword_recall("Presidency University has 7 Departments.", ["7"]), 1.0
        )

    def test_a_single_digit_still_has_to_be_the_right_one(self):
        self.assertEqual(
            answer_keyword_recall("The programme has 60 credit hours", ["36"]), 0.0
        )

    def test_alternative_counts_as_the_same_fact(self):
        self.assertEqual(
            answer_keyword_recall(
                "The Admission Fest was held in 2026",
                ["এডমিশন ফেস্ট"],
                {"এডমিশন ফেস্ট": ["Admission Fest"]},
            ),
            1.0,
        )

    def test_alternative_does_not_weaken_the_fact(self):
        # The alternative is one surface form of the fact, not a second fact.
        self.assertEqual(
            answer_keyword_recall(
                "An unrelated answer about the library",
                ["স্কলারশিপ"],
                {"স্কলারশিপ": ["scholarship"]},
            ),
            0.0,
        )


class TestRetrievalRecall(unittest.TestCase):
    """Retrieval recall asks whether the *evidence* came back."""

    def test_a_passage_carrying_the_fact_counts(self):
        self.assertTrue(
            evidence_contains(["The library fine is Tk. 20 per day."], ["20"])
        )

    def test_a_passage_without_the_fact_does_not(self):
        self.assertFalse(
            evidence_contains(["The library is open every day of the week."], ["20"])
        )

    def test_the_fact_may_be_in_another_passage_of_the_retrieval(self):
        self.assertTrue(
            evidence_contains(
                ["The university was founded in 2003.", "It has 21 faculty members."],
                ["21"],
            )
        )

    def test_the_right_page_is_not_enough_without_the_fact(self):
        # The retriever can bring back the right *document* and still miss
        # the answer inside it.  Scoring on the title would call this a hit.
        self.assertFalse(
            evidence_contains(["The Modern Library charges fines."], ["20"])
        )

    def test_alternatives_count_for_retrieval_too(self):
        self.assertTrue(
            evidence_contains(
                ["The curriculum has 134+6 credit hours."],
                ["140"],
                {"140": ["134+6"]},
            )
        )


class TestMetrics(unittest.TestCase):
    def test_derived_values(self):
        metrics = Metrics(
            answerable_total=10,
            answerable_answered=8,
            keyword_recall_sum=4.0,
            citation_accuracy_sum=6.0,
            fully_cited=4,
            retrieval_hits=7,
            answered_with_citation=8,
            unanswerable_total=5,
            correct_refusals=4,
            hallucinations=1,
            total_ms=1000.0,
        )
        self.assertAlmostEqual(metrics.answer_rate, 0.8)
        self.assertAlmostEqual(metrics.mean_keyword_recall, 0.4)
        self.assertAlmostEqual(metrics.mean_citation_accuracy, 0.75)
        self.assertAlmostEqual(metrics.fully_cited_rate, 0.5)
        self.assertAlmostEqual(metrics.retrieval_hit_rate, 0.7)
        self.assertAlmostEqual(metrics.refusal_accuracy, 0.8)
        self.assertAlmostEqual(metrics.hallucination_rate, 0.2)

    def test_empty_metrics_are_safe(self):
        metrics = Metrics()
        self.assertEqual(metrics.answer_rate, 0.0)
        self.assertEqual(metrics.mean_latency_ms, 0.0)


class ScriptedProvider(LLMProvider):
    """Returns a canned answer, optionally with a refusal marker."""

    name = "scripted"

    def __init__(self, text: str = "The library opens at nine. [S1]"):
        super().__init__("scripted-1")
        self.text = text

    def generate(self, prompt, *, system="", temperature=0.1, max_tokens=900):
        if "could not find" in self.text.lower():
            return LLMResult(text=self.text, ok=True, provider=self.name)
        return LLMResult(text=self.text, ok=True, provider=self.name)


def make_assistant(text: str, *, gate: str = "open") -> GroundedAssistant:
    """An assistant over a one-chunk fake corpus.

    ``gate="open"`` opens every gate condition, so the provider is always
    reached -- that is what the harness tests need, because they are about
    what the harness *counts*.

    ``gate="shipped"`` keeps the real lexical and coverage conditions and
    only opens the score threshold, which the fake corpus cannot reach:
    it has no dense vectors, so its best possible confidence is 0.5.
    """
    settings = Settings.from_env()
    if gate == "open":
        settings.refuse_threshold = 0.0
        settings.refuse_min_lexical = 0.0
        settings.refuse_min_coverage = 0.0
    elif gate == "shipped":
        settings.refuse_threshold = 0.0
    else:
        raise ValueError(f"unknown gate: {gate}")
    body = "The library opens at nine in the morning and closes at eight in the evening."
    chunk = Chunk(
        chunk_id="d1#0000",
        doc_id="d1",
        title="Library Handbook",
        text=body,
        tokens=content_tokens(body),
        page=2,
    )
    document = Document(doc_id="d1", title="Library Handbook", path="x")
    index = CorpusIndex(documents=[document], chunks=[chunk], embeddings=None, manifest={})
    retriever = HybridRetriever(index, settings)
    return GroundedAssistant(retriever, ScriptedProvider(text), settings)


class TestBenchmarkIO(unittest.TestCase):
    def test_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "questions.json"
            questions = [
                BenchmarkQuestion(id="A001", question="When does the library open?",
                                  answerable=True, expected_keywords=["nine"]),
                BenchmarkQuestion(id="U001", question="Who won the match?", answerable=False),
            ]
            save_benchmark(questions, path)
            loaded = load_benchmark(path)
            self.assertEqual(len(loaded), 2)
            self.assertTrue(loaded[0].answerable)
            self.assertFalse(loaded[1].answerable)
            self.assertEqual(loaded[0].expected_keywords, ["nine"])

    def test_missing_file(self):
        with self.assertRaises(FileNotFoundError):
            load_benchmark(Path("does-not-exist.json"))


class TestRunner(unittest.TestCase):
    def test_scores_answerable_and_unanswerable(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "q.json"
            save_benchmark(
                [
                    BenchmarkQuestion(
                        id="A001",
                        question="When does the library open?",
                        answerable=True,
                        expected_keywords=["nine"],
                        expected_documents=["Library Handbook"],
                    ),
                    BenchmarkQuestion(
                        id="U001",
                        question="Who won the cricket match yesterday?",
                        answerable=False,
                    ),
                ],
                path,
            )
            assistant = make_assistant("The library opens at nine. [S1]", gate="shipped")
            report = run_benchmark(assistant, Settings.from_env(), questions_path=path)

            self.assertEqual(report.metrics.answerable_total, 1)
            self.assertEqual(report.metrics.unanswerable_total, 1)
            self.assertEqual(report.metrics.answerable_answered, 1)
            self.assertEqual(report.metrics.correct_refusals, 1)
            self.assertIn("CAMPUS.PU benchmark report", report.render())

    def test_answering_an_unanswerable_question_is_a_miss(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "q.json"
            save_benchmark(
                [
                    BenchmarkQuestion(
                        id="U001",
                        question="How many evening hours does the library stay open?",
                        answerable=False,
                    )
                ],
                path,
            )
            assistant = make_assistant("The library stays open until eight. [S1]")
            report = run_benchmark(assistant, Settings.from_env(), questions_path=path)
            self.assertEqual(report.metrics.hallucinations, 1)
            self.assertEqual(len(report.misses), 1)

    def test_report_is_json_serialisable(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "q.json"
            out = Path(tmp) / "report.json"
            save_benchmark(
                [BenchmarkQuestion(id="A001", question="When does the library open?",
                                  answerable=True, expected_keywords=["nine"])],
                path,
            )
            assistant = make_assistant("The library opens at nine. [S1]")
            report = run_benchmark(assistant, Settings.from_env(), questions_path=path, output=out)
            self.assertTrue(out.exists())
            payload = json.loads(out.read_text(encoding="utf-8"))
            self.assertIn("metrics", payload)
            self.assertEqual(payload["metrics"]["answerable"]["total"], 1)

    def test_a_backend_failure_is_not_counted_as_a_refusal(self):
        """A crash must not be credited as a correct refusal."""

        class BrokenProvider(LLMProvider):
            name = "broken"

            def __init__(self):
                super().__init__("broken-1")

            def generate(self, prompt, *, system="", temperature=0.1, max_tokens=900):
                return LLMResult(ok=False, provider=self.name, error="connection refused")

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "q.json"
            save_benchmark(
                [
                    BenchmarkQuestion(
                        id="U001",
                        question="How many evening hours does the library stay open?",
                        answerable=False,
                    )
                ],
                path,
            )
            assistant = make_assistant("irrelevant")
            assistant.provider = BrokenProvider()
            report = run_benchmark(assistant, Settings.from_env(), questions_path=path)

            self.assertEqual(report.metrics.errors, 1)
            self.assertEqual(report.metrics.correct_refusals, 0)
            self.assertEqual(report.metrics.hallucinations, 0)
            self.assertEqual(report.metrics.refusal_accuracy, 0.0)


class TestShippedDefaults(unittest.TestCase):
    """The shipped defaults must be the ones that were evaluated.

    The loader used to pass an empty string for ``llm_model``, which
    silently overrode the dataclass default and made the provider ask
    for a model nobody had installed.  Every answer came back empty with
    a warning, and the service looked healthy because the health check
    does not generate anything.

    The default is now an empty name, and the provider resolves it to
    the Gemini default -- the model the benchmark was run against.  A
    name that is not a Gemini model name is still ignored rather than
    sent to Google and rejected with a 404.
    """

    def test_the_default_model_is_the_one_that_is_installed(self):
        from campus_pu.config import Settings
        from campus_pu.llm.http_providers import DEFAULT_GEMINI_MODEL, resolve_gemini_model

        # The dataclass default is empty on purpose: the provider
        # chooses the model rather than being handed a name that is not
        # installed.
        self.assertEqual(Settings().llm_model, "")
        self.assertEqual(
            resolve_gemini_model(Settings.from_env().llm_model), DEFAULT_GEMINI_MODEL
        )

    def test_the_loader_does_not_override_the_dataclass_defaults(self):
        from dataclasses import fields

        from campus_pu.config import Settings

        settings = Settings.from_env()
        for field in fields(Settings):
            if field.name in ("root", "corpus_dir", "index_dir", "cache_dir"):
                continue
            self.assertEqual(
                getattr(settings, field.name),
                field.default,
                f"{field.name}: the loader's default differs from the dataclass",
            )

    def test_the_environment_still_wins(self):
        import os

        from campus_pu.config import Settings

        os.environ["CAMPUS_PU_LLM_MODEL"] = "some-other-model"
        try:
            self.assertEqual(Settings.from_env().llm_model, "some-other-model")
        finally:
            del os.environ["CAMPUS_PU_LLM_MODEL"]


if __name__ == "__main__":
    unittest.main()
