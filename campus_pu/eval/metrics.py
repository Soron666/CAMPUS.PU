"""Metrics for the CAMPUS.PU benchmark.

Three families of measurement, one per claim the project makes.

Answerable questions
    Did the system find the right passage (``retrieval_hit``), answer from
    it (``keyword_recall``), and attach a citation that actually supports
    the sentence (``citation_accuracy``, ``fully_cited``)?

Unanswerable questions
    Did the system refuse (``refusal_correct``) instead of inventing?

Overall
    Citation accuracy and refusal accuracy are the two headline numbers in
    the report, because they are the two claims that distinguish a grounded
    assistant from a chat model.  A miss is reported, not hidden.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Iterable

from ..textproc import content_tokens, tokenize


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").lower()).strip()


def _join_digit_groups(text: str) -> str:
    """Drop the separator inside a number so ``1958-066736`` == ``1958066736``.

    This is typography, not fact.  A phone number written with a hyphen and
    the same number written without one are the same answer.
    """

    return re.sub(r"(?<=\d)[-,](?=\d)", "", text or "")


_MONTHS = {
    "jan": "january",
    "feb": "february",
    "mar": "march",
    "apr": "april",
    "jun": "june",
    "jul": "july",
    "aug": "august",
    "sep": "september",
    "sept": "september",
    "oct": "october",
    "nov": "november",
    "dec": "december",
}


def _expand_months(text: str) -> str:
    """Write "Aug" and "August" the same way.

    A date written out in full is the same date as the same date abbreviated.
    """

    def replace(match: re.Match[str]) -> str:
        return _MONTHS[match.group(0).lower()]

    return re.sub(r"(?<![A-Za-z])(Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)(?![A-Za-z])", replace, text or "")


def _keyword_tokens(text: str) -> list[str]:
    """The content words a keyword must contribute to an answer.

    Stop words are excluded: ``Honesty and Integrity`` should not fail
    because the answer said "Honesty, Integrity" without the "and".

    Single characters are dropped too -- except numbers, because in a fact
    a single digit *is* the fact.  "7 departments" must satisfy the keyword
    "7", even though a lone "7" carries almost no lexical signal and the
    retriever is right to ignore it there.
    """

    prepared = _expand_months(_join_digit_groups(text))
    tokens = tokenize(prepared, drop_stopwords=True)
    return [token for token in tokens if len(token) > 1 or token.isdigit()]


def evidence_contains(
    evidence: Iterable[str],
    expected_keywords: Iterable[str],
    alternatives: dict[str, list[str]] | None = None,
) -> bool:
    """Did the retriever bring back a passage that carries the answer?

    This is retrieval recall, as the proposal defines it: "a supporting
    passage appears in the top-k results".  The test is whether the
    retrieved evidence contains the fact -- not whether it came from the
    one page the benchmark author had in mind.  The same fact is often
    stated on several pages, and a retriever that finds it on a different
    page has succeeded.

    Scoring on the page title instead would measure "did you pick exactly
    the page I had in mind", which is not retrieval quality, and it would
    mark a correct retrieval as a miss.
    """

    keywords = [k for k in expected_keywords if k and k.strip()]
    if not keywords:
        return False
    alternatives = alternatives or {}

    chunks = [tokenize(_expand_months(_join_digit_groups(text))) for text in evidence]
    token_sets = [set(tokens) for tokens in chunks]
    if not token_sets:
        return False

    for keyword in keywords:
        forms = [keyword] + [str(a) for a in alternatives.get(keyword, [])]
        for form in forms:
            required = _keyword_tokens(form)
            if not required:
                continue
            if any(
                all(token in tokens for token in required) for tokens in token_sets
            ):
                return True
    return False


def answer_keyword_recall(
    answer: str,
    expected_keywords: Iterable[str],
    alternatives: dict[str, list[str]] | None = None,
) -> float:
    """Share of the expected key facts that appear in the answer.

    Matching is token-aware and case-insensitive: a keyword counts as
    present when all of its content words appear in the answer.  This is
    deliberately generous about phrasing and strict about facts -- a
    paraphrase that keeps every key term is a correct answer, and a vague
    sentence that drops the number is not.

    ``alternatives`` lets one fact be written in several ways -- the same
    term in Bangla and in English, a number with or without its separator.
    The canonical keyword and its alternatives are the same fact, so any one
    of them being present counts.
    """

    keywords = [k for k in expected_keywords if k and k.strip()]
    if not keywords:
        return 0.0

    answer_tokens = set(tokenize(_expand_months(_join_digit_groups(answer))))
    alternatives = alternatives or {}

    hit = 0
    for keyword in keywords:
        forms = [keyword] + [str(a) for a in alternatives.get(keyword, [])]
        matched = False
        for form in forms:
            required = _keyword_tokens(form)
            if not required:
                continue
            if all(token in answer_tokens for token in required):
                matched = True
                break
        if matched:
            hit += 1
    return hit / len(keywords)


def _token_overlap(a: str, b: str) -> float:
    tokens_a = set(content_tokens(a))
    tokens_b = set(content_tokens(b))
    if not tokens_a or not tokens_b:
        return 0.0
    return len(tokens_a & tokens_b) / len(tokens_a)


@dataclass
class Metrics:
    """Aggregate numbers for a benchmark run."""

    # -- answerable subset --
    answerable_total: int = 0
    answerable_answered: int = 0
    keyword_recall_sum: float = 0.0
    citation_accuracy_sum: float = 0.0
    fully_cited: int = 0
    retrieval_hits: int = 0
    answered_with_citation: int = 0

    # -- unanswerable subset --
    unanswerable_total: int = 0
    correct_refusals: int = 0
    hallucinations: int = 0

    # -- failures: the system could not run, which is not a refusal --
    errors: int = 0
    error_ids: list[str] = field(default_factory=list)

    # -- timing --
    total_ms: float = 0.0

    extra: dict[str, Any] = field(default_factory=dict)

    # -- derived ------------------------------------------------------
    @property
    def answer_rate(self) -> float:
        """Share of answerable questions that produced an answer at all."""

        if not self.answerable_total:
            return 0.0
        return self.answerable_answered / self.answerable_total

    @property
    def mean_keyword_recall(self) -> float:
        if not self.answerable_total:
            return 0.0
        return self.keyword_recall_sum / self.answerable_total

    @property
    def mean_citation_accuracy(self) -> float:
        """Citation accuracy over the answerable questions that were answered."""

        if not self.answerable_answered:
            return 0.0
        return self.citation_accuracy_sum / self.answerable_answered

    @property
    def fully_cited_rate(self) -> float:
        if not self.answerable_answered:
            return 0.0
        return self.fully_cited / self.answerable_answered

    @property
    def retrieval_hit_rate(self) -> float:
        if not self.answerable_total:
            return 0.0
        return self.retrieval_hits / self.answerable_total

    @property
    def cited_answer_rate(self) -> float:
        if not self.answerable_answered:
            return 0.0
        return self.answered_with_citation / self.answerable_answered

    @property
    def refusal_accuracy(self) -> float:
        """Share of unanswerable questions the system refused to answer.

        Only questions the system actually managed to run are counted. A
        question where the model backend failed is not a refusal, and
        including it would turn a crash into a pass.
        """

        scored = self.unanswerable_total - self.errors
        if scored <= 0:
            return 0.0
        return self.correct_refusals / scored

    @property
    def hallucination_rate(self) -> float:
        """Share of unanswerable questions the system answered anyway."""

        scored = self.unanswerable_total - self.errors
        if scored <= 0:
            return 0.0
        return self.hallucinations / scored

    @property
    def error_rate(self) -> float:
        """Share of questions where the system could not run at all."""

        total = self.answerable_total + self.unanswerable_total
        if not total:
            return 0.0
        return self.errors / total

    @property
    def mean_latency_ms(self) -> float:
        total = self.answerable_total + self.unanswerable_total
        if not total:
            return 0.0
        return self.total_ms / total

    def to_dict(self) -> dict[str, Any]:
        return {
            "answerable": {
                "total": self.answerable_total,
                "answered": self.answerable_answered,
                "answer_rate": round(self.answer_rate, 4),
                "mean_keyword_recall": round(self.mean_keyword_recall, 4),
                "mean_citation_accuracy": round(self.mean_citation_accuracy, 4),
                "fully_cited_rate": round(self.fully_cited_rate, 4),
                "cited_answer_rate": round(self.cited_answer_rate, 4),
                "retrieval_hit_rate": round(self.retrieval_hit_rate, 4),
            },
            "unanswerable": {
                "total": self.unanswerable_total,
                "correct_refusals": self.correct_refusals,
                "refusal_accuracy": round(self.refusal_accuracy, 4),
                "hallucinations": self.hallucinations,
                "hallucination_rate": round(self.hallucination_rate, 4),
            },
            "errors": {
                "count": self.errors,
                "rate": round(self.error_rate, 4),
                "question_ids": self.error_ids[:40],
            },
            "timing": {
                "total_ms": round(self.total_ms, 1),
                "mean_latency_ms": round(self.mean_latency_ms, 1),
            },
            "extra": self.extra,
        }


def citation_accuracy(report) -> float:
    """The accuracy of a citation report, or 0.0 when there are no citations."""

    if report is None:
        return 0.0
    return report.accuracy


def refusal_accuracy(answer, expected: bool) -> float:
    """1.0 when the refusal behaviour matched what was expected."""

    return 1.0 if bool(answer.refused) == bool(expected) else 0.0
