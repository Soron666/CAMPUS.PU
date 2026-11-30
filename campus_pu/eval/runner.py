"""The benchmark runner.

Runs every question through the assistant and produces the numbers that
go into the report.  Three things this runner does that a naive loop does
not:

*   It scores an answerable question that was *refused* as a miss, and
    says so.  A refusal on an answerable question is a failure of the
    retrieval gate, and hiding it inside an average would make the system
    look better than it is.
*   It checks the unanswerable questions themselves.  If a passage from an
    ``expected_documents`` entry was retrieved for an unanswerable
    question, the question was not actually unanswerable and the benchmark
    is defective.  That is reported separately from the system's errors.
*   It can run the questions concurrently.  The questions are independent,
    and a benchmark nobody re-runs after a change is a benchmark that
    only ever gets run once.
"""

from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..config import Settings
from ..grounding.answerer import GroundedAssistant
from ..textproc import snippet
from .benchmark import BenchmarkQuestion, load_benchmark
from .metrics import Metrics, answer_keyword_recall, evidence_contains


@dataclass
class QuestionResult:
    """The outcome of one benchmark question."""

    id: str
    question: str
    answerable: bool
    category: str
    refused: bool = False
    refusal_reason: str = ""
    error: str = ""
    keyword_recall: float = 0.0
    citation_total: int = 0
    citation_supported: int = 0
    citation_accuracy: float = 0.0
    fully_cited: bool = False
    retrieval_hit: bool = False
    top_source: str = ""
    confidence: float = 0.0
    latency_ms: float = 0.0
    answer_excerpt: str = ""
    answer_text: str = ""
    retrieved_chunk_ids: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    notes: str = ""
    #: Which backend actually answered this question.  It is recorded per
    #: question, not once per run, because the ``auto`` provider chain
    #: resolves once at the start -- and if the model server is down when
    #: a slice starts, the whole slice is answered by the deterministic
    #: fallback and looks perfectly healthy.
    provider: str = ""
    model: str = ""

    @property
    def failed(self) -> bool:
        """The system could not run for this question.

        A failure is not a refusal.  Counting one as the other would
        credit the system for a crash, and it happened once during
        development -- the model server went down mid-run and 27
        unanswerable questions "passed" because every request to it
        failed.
        """

        return bool(self.error)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "question": self.question,
            "answerable": self.answerable,
            "category": self.category,
            "refused": self.refused,
            "refusal_reason": self.refusal_reason,
            "error": self.error,
            "failed": self.failed,
            "keyword_recall": round(self.keyword_recall, 4),
            "citation_total": self.citation_total,
            "citation_supported": self.citation_supported,
            "citation_accuracy": round(self.citation_accuracy, 4),
            "fully_cited": self.fully_cited,
            "retrieval_hit": self.retrieval_hit,
            "top_source": self.top_source,
            "confidence": round(self.confidence, 4),
            "latency_ms": round(self.latency_ms, 1),
            "answer_excerpt": self.answer_excerpt,
            "answer_text": self.answer_text,
            "retrieved_chunk_ids": self.retrieved_chunk_ids,
            "warnings": self.warnings,
            "notes": self.notes,
            "provider": self.provider,
            "model": self.model,
        }


@dataclass
class EvalReport:
    """Everything one benchmark run produced."""

    metrics: Metrics = field(default_factory=Metrics)
    results: list[QuestionResult] = field(default_factory=list)
    provider: str = ""
    model: str = ""
    started_at: str = ""
    duration_s: float = 0.0
    corpus: dict[str, Any] = field(default_factory=dict)
    benchmark_defects: list[str] = field(default_factory=list)
    misses: list[QuestionResult] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "provider": self.provider,
            "model": self.model,
            "providers_used": self.providers_used(),
            "started_at": self.started_at,
            "duration_s": round(self.duration_s, 2),
            "corpus": self.corpus,
            "metrics": self.metrics.to_dict(),
            "benchmark_defects": self.benchmark_defects,
            "misses": [m.to_dict() for m in self.misses],
            "results": [r.to_dict() for r in self.results],
        }

    def providers_used(self) -> dict[str, int]:
        """Which backends actually answered, and how often each did.

        The ``auto`` provider chain is resolved once, when the run
        starts.  A slice that begins while the model server is down is
        therefore answered *entirely* by the deterministic fallback, and
        it looks exactly as healthy as a real one.  Counting the
        backends per question is what makes that visible.
        """

        counts: dict[str, int] = {}
        for result in self.results:
            name = result.provider or self.provider or "unknown"
            counts[name] = counts.get(name, 0) + 1
        return counts

    def mixed_providers(self) -> list[str]:
        """The backends that answered, when more than one did."""

        return sorted(name for name in self.providers_used() if name)

    def render(self) -> str:
        """A readable report for the terminal and for the write-up."""

        m = self.metrics
        lines: list[str] = []
        lines.append("CAMPUS.PU benchmark report")
        lines.append("=" * 62)
        lines.append(f"  provider        : {self.provider} / {self.model or '-'}")
        used = self.providers_used()
        if len(used) > 1:
            detail = ", ".join(f"{name} x{count}" for name, count in sorted(used.items()))
            lines.append(f"  MIXED PROVIDERS : {detail}")
        lines.append(f"  duration        : {self.duration_s:.1f}s")
        if self.corpus:
            lines.append(
                f"  corpus          : {self.corpus.get('documents', '?')} documents, "
                f"{self.corpus.get('chunks', '?')} chunks"
            )
        lines.append("")

        lines.append("ANSWERABLE QUESTIONS")
        lines.append("-" * 62)
        lines.append(f"  total                       : {m.answerable_total}")
        lines.append(f"  produced an answer          : {m.answerable_answered}"
                     f"  ({m.answer_rate:.0%})")
        lines.append(f"  mean keyword recall         : {m.mean_keyword_recall:.3f}")
        lines.append(f"  retrieval hit rate          : {m.retrieval_hit_rate:.3f}")
        lines.append(f"  mean citation accuracy      : {m.mean_citation_accuracy:.3f}")
        lines.append(f"  answers fully cited         : {m.fully_cited_rate:.0%}")
        lines.append(f"  answers with >=1 citation   : {m.cited_answer_rate:.0%}")
        lines.append("")

        lines.append("UNANSWERABLE QUESTIONS")
        lines.append("-" * 62)
        lines.append(f"  total                       : {m.unanswerable_total}")
        lines.append(f"  correctly refused           : {m.correct_refusals}"
                     f"  ({m.refusal_accuracy:.0%})")
        lines.append(f"  answered anyway             : {m.hallucinations}"
                     f"  ({m.hallucination_rate:.0%})")
        lines.append("")

        if m.errors:
            lines.append("SYSTEM ERRORS (neither answered nor refused)")
            lines.append("-" * 62)
            lines.append(f"  questions the system could not run : {m.errors}")
            lines.append("  These are excluded from the refusal and answer")
            lines.append("  rates.  A failed request is not a refusal.")
            lines.append("")

        lines.append("LATENCY")
        lines.append("-" * 62)
        lines.append(f"  mean per question           : {m.mean_latency_ms:.0f} ms")
        lines.append(f"  total                       : {m.total_ms / 1000:.1f} s")
        lines.append("")

        if self.benchmark_defects:
            lines.append("BENCHMARK DEFECTS (not system errors)")
            lines.append("-" * 62)
            for defect in self.benchmark_defects:
                lines.append(f"  ! {defect}")
            lines.append("")

        if self.misses:
            lines.append(f"MISSES ({len(self.misses)})")
            lines.append("-" * 62)
            for miss in self.misses[:20]:
                reason = (
                    "refused"
                    if miss.refused
                    else f"recall={miss.keyword_recall:.2f}, "
                         f"cite={miss.citation_accuracy:.2f}"
                )
                lines.append(f"  {miss.id}  {reason:<28} {snippet(miss.question, 70)}")
            if len(self.misses) > 20:
                lines.append(f"  ... and {len(self.misses) - 20} more")
            lines.append("")

        return "\n".join(lines)


def _documents_match(source_title: str, expected: list[str]) -> bool:
    """Whether a retrieved source belongs to an expected document."""

    if not expected:
        return False
    lowered = (source_title or "").lower()
    for target in expected:
        target_lowered = (target or "").lower()
        if not target_lowered:
            continue
        if target_lowered in lowered or lowered in target_lowered:
            return True
    return False


def _score_one(
    assistant: GroundedAssistant,
    question: BenchmarkQuestion,
) -> tuple[QuestionResult, bool]:
    """Ask one question and score it.

    Returns the result, and whether the question turned out to be
    defective -- an "unanswerable" question whose own expected document
    came back is a defect in the question, not a success for the system.
    """

    answer = assistant.ask(question.question)
    report = answer.citations

    # Retrieval is scored on what the retriever found, not on what the
    # student was shown.  A refusal shows only the top few passages, so
    # scoring from `sources` would hide a retrieval that succeeded.
    #
    # A retrieval hit means *the answer came back* -- a retrieved passage
    # carries the expected fact.  Scoring it on the document title instead
    # would ask the retriever to pick the one page the benchmark author had
    # in mind, which is not what retrieval recall means.  The proposal
    # states it plainly: a supporting passage appears in the top-k.
    retrieved_texts = list(answer.retrieved_texts)
    retrieved_titles = list(answer.retrieved_documents) or [
        source.get("document", "") for source in answer.sources
    ]
    if question.answerable:
        retrieval_hit = evidence_contains(
            retrieved_texts, question.expected_keywords, question.keyword_alternatives
        )
    else:
        # An unanswerable question has no expected fact, so "did the right
        # document come back" is the only meaningful test available.
        retrieval_hit = any(
            _documents_match(title, question.expected_documents)
            for title in retrieved_titles
        )

    recall = 0.0
    if question.answerable and not answer.refused:
        recall = answer_keyword_recall(
            answer.text, question.expected_keywords, question.keyword_alternatives
        )

    result = QuestionResult(
        id=question.id,
        question=question.question,
        answerable=question.answerable,
        category=question.category,
        refused=answer.refused,
        refusal_reason=answer.refusal_reason,
        error=answer.error,
        keyword_recall=recall,
        citation_total=report.total if report else 0,
        citation_supported=report.supported if report else 0,
        citation_accuracy=report.accuracy if report else 0.0,
        fully_cited=bool(report.is_fully_cited) if report else False,
        retrieval_hit=retrieval_hit,
        top_source=retrieved_titles[0] if retrieved_titles else "",        confidence=answer.confidence,
        latency_ms=answer.elapsed_ms,
        answer_excerpt=snippet(answer.text, 200),
        answer_text=answer.text,
        retrieved_chunk_ids=list(answer.retrieved_chunk_ids),
        warnings=list(answer.warnings),
        notes=question.notes,
        provider=answer.provider,
        model=answer.model,
    )

    defect = bool(
        not question.answerable and retrieval_hit and question.expected_documents
    )
    return result, defect


def _print_progress(index: int, total: int, result: QuestionResult) -> None:
    status = "REFUSED" if result.refused else "ANSWERED"
    print(
        f"  [{index:>3}/{total}] {result.id:<6} {status:<9} "
        f"recall={result.keyword_recall:.2f} cite={result.citation_accuracy:.2f} "
        f"{result.latency_ms:.0f}ms",
        flush=True,
    )


def run_benchmark(
    assistant: GroundedAssistant,
    settings: Settings,
    *,
    questions_path: Path | str | None = None,
    limit: int = 0,
    start: int = 0,
    output: Path | str | None = None,
    verbose: bool = False,
    workers: int = 1,
) -> EvalReport:
    """Run the benchmark and return the report.

    ``start`` and ``limit`` select a slice of the question set.  A local
    model on a CPU takes tens of seconds per question, so a full run does
    not fit in one sitting; running the set in slices and merging the
    reports is how the whole thing gets measured.

    The open web is **off** for the duration of the run.  The benchmark
    measures what the university's own corpus can answer, and a set of
    numbers that changes with the weather -- because a search engine was
    up or down, or because a cricket match happened -- is not a
    measurement of anything.  The web door is a good door, but it is a
    door and the benchmark is not standing in it.
    """

    previous_web = os.environ.get("CAMPUS_PU_WEB_SEARCH")
    os.environ["CAMPUS_PU_WEB_SEARCH"] = "0"
    try:
        return _run_benchmark(
            assistant,
            settings,
            questions_path=questions_path,
            limit=limit,
            start=start,
            output=output,
            verbose=verbose,
            workers=workers,
        )
    finally:
        if previous_web is None:
            os.environ.pop("CAMPUS_PU_WEB_SEARCH", None)
        else:
            os.environ["CAMPUS_PU_WEB_SEARCH"] = previous_web


def _run_benchmark(
    assistant: GroundedAssistant,
    settings: Settings,
    *,
    questions_path: Path | str | None = None,
    limit: int = 0,
    start: int = 0,
    output: Path | str | None = None,
    verbose: bool = False,
    workers: int = 1,
) -> EvalReport:
    """The body of the benchmark, with the web door already closed."""

    questions = load_benchmark(questions_path)
    if start:
        questions = questions[start:]
    if limit:
        questions = questions[:limit]

    metrics = Metrics()
    results: list[QuestionResult] = []
    defects: list[str] = []
    scored: list[tuple[QuestionResult, bool]] = []

    started = time.perf_counter()
    started_at = time.strftime("%Y-%m-%dT%H:%M:%S")

    if workers > 1:
        from concurrent.futures import ThreadPoolExecutor

        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = [
                pool.submit(_score_one, assistant, question) for question in questions
            ]
            for index, future in enumerate(futures, start=1):
                result, defect = future.result()
                scored.append((result, defect))
                if verbose:
                    _print_progress(index, len(questions), result)
    else:
        for index, question in enumerate(questions, start=1):
            result, defect = _score_one(assistant, question)
            scored.append((result, defect))
            if verbose:
                _print_progress(index, len(questions), result)

    by_id = {q.id: q for q in questions}
    for result, defect in scored:
        question = by_id[result.id]

        if result.failed:
            # The system could not run.  It neither answered nor
            # refused, so it counts as neither.
            metrics.errors += 1
            metrics.error_ids.append(result.id)
            metrics.total_ms += result.latency_ms
            results.append(result)
            continue

        if question.answerable:
            metrics.answerable_total += 1
            metrics.total_ms += result.latency_ms
            if not result.refused:
                metrics.answerable_answered += 1
                metrics.keyword_recall_sum += result.keyword_recall
                metrics.citation_accuracy_sum += result.citation_accuracy
                if result.fully_cited:
                    metrics.fully_cited += 1
                if result.citation_total:
                    metrics.answered_with_citation += 1
            if result.retrieval_hit:
                metrics.retrieval_hits += 1
        else:
            metrics.unanswerable_total += 1
            metrics.total_ms += result.latency_ms
            if result.refused:
                metrics.correct_refusals += 1
            else:
                metrics.hallucinations += 1
            if defect:
                defects.append(
                    f"{question.id}: an unanswerable question retrieved "
                    f"'{question.expected_documents[0]}' -- the question is "
                    f"probably answerable from the corpus."
                )

        results.append(result)

    misses = [
        r
        for r in results
        if (
            r.answerable
            and not r.failed
            and (
                r.refused
                or r.keyword_recall < 0.5
                or r.citation_accuracy < 0.5
            )
        )
        or (not r.answerable and not r.failed and not r.refused)
    ]

    duration = time.perf_counter() - started

    report = EvalReport(
        metrics=metrics,
        results=results,
        provider=assistant.provider.name,
        model=assistant.provider.model,
        started_at=started_at,
        duration_s=duration,
        benchmark_defects=defects,
        misses=misses,
    )

    if output:
        target = Path(output)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(
            json.dumps(report.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8"
        )

    return report
