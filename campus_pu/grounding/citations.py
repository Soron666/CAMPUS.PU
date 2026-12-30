"""Citation parsing and verification.

A citation is only worth something if it points at the passage that
actually supports the sentence it is attached to.  This module extracts
the citations from a generated answer, checks that each label exists in
the sources that were offered, and measures how much of the sentence is
actually present in the cited passage.

The measurement is containment of the sentence's content words inside the
cited passage's content words.  Containment, not Jaccard: a short factual
sentence ("The credit is 3.0.") quoted from a long passage should be judged
fully supported, and Jaccard would punish it for the passage's length.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from ..textproc import content_tokens, sentences

#: A citation marker.  ``S`` is a passage from the Presidency corpus and
#: ``P`` is a piece of the signed-in student's own record (their SIMS
#: record, their Classroom coursework, their calendar).  Both are real
#: sources, so both have to be recognised -- a citation to ``[P1]`` that
#: the verifier does not know about would be reported as an invalid
#: label, and the student would be told their own record was made up.
#:
#: ``E`` is an **external** source: a page from the open web that the
#: assistant searched because the corpus could not answer the question.
#: It is a real citation too, and the letter says whose words it is --
#: the answer quotes it as the web's, not as the university's.
#: A citation marker.  It may name more than one source: the model
#: writes "[P1, P2]" when a sentence rests on the student's timetable
#: **and** on the fact that Classroom is not connected, and that is a
#: citation, not an uncited sentence.  The markers are collected and
#: checked one by one.
CITATION_RE = re.compile(r"\[([SPE]\d+(?:\s*,\s*[SPE]\d+)*)\]")


def _split_labels(raw: str) -> list[str]:
    """The labels inside one citation marker: "P1, P2" -> ["P1", "P2"]."""

    return [part.strip() for part in (raw or "").split(",") if part.strip()]

# A sentence must share at least this fraction of its content words with the
# cited passage to be counted as supported.
SUPPORT_THRESHOLD = 0.35


@dataclass
class Citation:
    """One ``[S1]`` marker found in the answer."""

    label: str
    valid: bool
    support: float = 0.0
    sentence: str = ""
    reason: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "label": self.label,
            "valid": self.valid,
            "support": round(self.support, 4),
            "sentence": self.sentence,
            "reason": self.reason,
        }


@dataclass
class CitationReport:
    """The outcome of verifying every citation in an answer."""

    citations: list[Citation] = field(default_factory=list)
    uncited_sentences: list[str] = field(default_factory=list)
    invalid_labels: list[str] = field(default_factory=list)
    unsupported: list[Citation] = field(default_factory=list)
    cited_labels: list[str] = field(default_factory=list)

    @property
    def total(self) -> int:
        return len(self.citations)

    @property
    def valid(self) -> int:
        return sum(1 for c in self.citations if c.valid)

    @property
    def supported(self) -> int:
        return sum(1 for c in self.citations if c.valid and c.support >= SUPPORT_THRESHOLD)

    @property
    def accuracy(self) -> float:
        """Share of citations that point at a real, supporting passage."""

        if not self.citations:
            return 0.0
        return self.supported / len(self.citations)

    @property
    def is_fully_cited(self) -> bool:
        """True when every content sentence carries a citation."""

        return not self.uncited_sentences

    def to_dict(self) -> dict[str, Any]:
        return {
            "total": self.total,
            "valid": self.valid,
            "supported": self.supported,
            "accuracy": round(self.accuracy, 4),
            "cited_labels": self.cited_labels,
            "invalid_labels": self.invalid_labels,
            "uncited_sentences": self.uncited_sentences,
            "unsupported": [c.to_dict() for c in self.unsupported],
            "citations": [c.to_dict() for c in self.citations],
        }


def extract_labels(text: str) -> list[str]:
    """All citation labels in ``text``, in order, without duplicates."""

    seen: list[str] = []
    for raw in CITATION_RE.findall(text or ""):
        for label in _split_labels(raw):
            if label not in seen:
                seen.append(label)
    return seen


#: The words a note about a page that would not open begins with.
#:
#: A sentence that says a page could not be read is not a claim about
#: the world: it is the record's own note, and the interface shows it
#: to the student with the connections it belongs to.  Counting it as a
#: sentence that carried no citation made the interface warn about the
#: one sentence the student most needed to read -- and the warning sat
#: under a correct answer, which reads as though the answer were wrong.
GAP_NOTE_MARKERS = (
    "could not be read",
    "could not be reached",
    "nothing was found there",
)


def _is_content_sentence(sentence: str) -> bool:
    """Whether a sentence carries information worth citing."""

    stripped = sentence.strip()
    if len(stripped) < 12:
        return False
    if stripped.endswith(":"):
        return False
    if CITATION_RE.sub("", stripped).strip() in {"", "-", "*"}:
        return False
    # A line that is only a list marker or a heading is not a claim.
    if stripped.startswith("#"):
        return False
    # A note about a page that would not open is not a claim either.
    lowered = stripped.lower()
    if any(marker in lowered for marker in GAP_NOTE_MARKERS):
        return False
    return len(content_tokens(stripped)) >= 2


def containment(sentence: str, passage: str) -> float:
    """Fraction of the sentence's content words present in the passage."""

    sentence_words = set(content_tokens(sentence))
    if not sentence_words:
        return 0.0
    passage_words = set(content_tokens(passage))
    if not passage_words:
        return 0.0
    return len(sentence_words & passage_words) / len(sentence_words)


_COURSE_FACT_RE = re.compile(r"(?<![A-Za-z0-9])([A-Za-z]{2,4})[\s-]?(\d{3})(?!\d)")
_NUMBER_FACT_RE = re.compile(
    r"(?<![\w])(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?%?(?![\w])"
)


def _normalise_number(raw: str) -> str:
    """Compare numeric facts independent of commas and trailing zeroes."""

    percent = raw.endswith("%")
    value = raw[:-1] if percent else raw
    value = value.replace(",", "")
    whole, dot, fraction = value.partition(".")
    whole = whole.lstrip("0") or "0"
    fraction = fraction.rstrip("0")
    value = whole + (f".{fraction}" if dot and fraction else "")
    return value + ("%" if percent else "")


def _factual_identifiers(text: str) -> set[str]:
    """Numbers and course codes a cited passage must literally support.

    Token overlap can be high even when a model changes a fee, date, room
    or course number.  Those identifiers are checked separately so a
    paraphrase can pass, but an altered factual value cannot.
    """

    plain = CITATION_RE.sub("", text or "")
    facts: set[str] = set()
    for match in _COURSE_FACT_RE.finditer(plain):
        facts.add(f"course:{match.group(1).upper()}{match.group(2)}")
    plain = _COURSE_FACT_RE.sub(" ", plain)
    for match in _NUMBER_FACT_RE.finditer(plain):
        facts.add(f"number:{_normalise_number(match.group(0))}")
    return facts


_GENERIC_NUMBER_CONTEXT = frozenset(
    {
        "fee",
        "fees",
        "cost",
        "costs",
        "amount",
        "amounts",
        "total",
        "bdt",
        "taka",
        "tk",
        "date",
        "year",
        "month",
        "day",
    }
)


def _number_facts(text: str) -> list[tuple[str, frozenset[str]]]:
    """Numbers paired with the meaningful words in their local clause."""

    plain = CITATION_RE.sub("", text or "")
    facts: list[tuple[str, frozenset[str]]] = []
    clauses = [
        clause
        for sentence in sentences(plain)
        for clause in re.split(
            r"[;\n]+|\b(?:and|but|whereas|while)\b", sentence, flags=re.IGNORECASE
        )
    ]
    for clause in clauses:
        matches = list(_NUMBER_FACT_RE.finditer(clause))
        for index, match in enumerate(matches):
            left = (
                0
                if index == 0
                else (matches[index - 1].end() + match.start()) // 2
            )
            right = (
                len(clause)
                if index + 1 == len(matches)
                else (match.end() + matches[index + 1].start()) // 2
            )
            context_text = clause[left:right]
            context_text = _NUMBER_FACT_RE.sub(" ", context_text)
            context_text = _COURSE_FACT_RE.sub(" ", context_text)
            context = frozenset(
                token for token in content_tokens(context_text)
                if token not in _GENERIC_NUMBER_CONTEXT
            )
            facts.append((_normalise_number(match.group(0)), context))
    return facts


def _has_unsupported_identifier(sentence: str, passage: str) -> bool:
    """Does the sentence introduce a number or course code absent from its source?

    Numeric values must also remain attached to their local subject: a
    source containing both the application fee and tuition does not support
    swapping those two values in an answer.
    """

    if _factual_identifiers(sentence) - _factual_identifiers(passage):
        return True

    passage_numbers = _number_facts(passage)
    for value, context in _number_facts(sentence):
        if not context:
            continue
        matching_contexts = [
            source_context for source_value, source_context in passage_numbers
            if source_value == value and source_context
        ]
        if matching_contexts and all(
            context.isdisjoint(source_context) for source_context in matching_contexts
        ):
            return True
    return False


def _is_citation_fragment(text: str) -> bool:
    """Whether a fragment consists only of citation markers."""

    stripped = CITATION_RE.sub("", text or "").strip(" \t\r\n.,;:()[]")
    return stripped == "" and bool(CITATION_RE.search(text or ""))


def sentences_with_citations(text: str) -> list[str]:
    """Split into sentences, keeping citation markers with their sentence.

    A model often writes its citation after the full stop -- "The fee is
    3,500 BDT. [S1]" -- which a naive sentence split turns into two
    fragments, with the citation orphaned from the claim it supports.
    That orphan would make the sentence look uncited and the citation
    look unsupported, both of which are wrong.  Here the citation is
    pulled back onto the sentence it belongs to.
    """

    raw = sentences(text or "")
    merged: list[str] = []
    for fragment in raw:
        if _is_citation_fragment(fragment) and merged:
            merged[-1] = f"{merged[-1].rstrip()} {fragment.strip()}"
        else:
            merged.append(fragment)
    return merged


def verify_citations(answer: str, sources: dict[str, str]) -> CitationReport:
    """Check every citation in ``answer`` against ``sources``.

    ``sources`` maps a label (``"S1"``) to the passage text that was
    offered to the model under that label.
    """

    report = CitationReport()
    if not answer:
        return report

    for sentence in sentences_with_citations(answer):
        labels: list[str] = []
        for raw in CITATION_RE.findall(sentence):
            for label in _split_labels(raw):
                if label not in labels:
                    labels.append(label)
        if not labels:
            if _is_content_sentence(sentence):
                report.uncited_sentences.append(sentence.strip())
            continue

        for label in labels:
            passage = sources.get(label)
            if passage is None:
                citation = Citation(
                    label=label,
                    valid=False,
                    support=0.0,
                    sentence=sentence.strip(),
                    reason="The label does not correspond to any source that was offered.",
                )
                report.citations.append(citation)
                report.invalid_labels.append(label)
                report.unsupported.append(citation)
                continue

            support = containment(sentence, passage)
            valid = True
            reason = ""
            if _has_unsupported_identifier(sentence, passage):
                support = 0.0
                reason = (
                    "A factual number or course code in the sentence is absent "
                    f"from the cited passage {label}."
                )
            elif support < SUPPORT_THRESHOLD:
                reason = (
                    f"Only {support:.0%} of the sentence's key words appear in "
                    f"{label}."
                )
            citation = Citation(
                label=label,
                valid=valid,
                support=support,
                sentence=sentence.strip(),
                reason=reason,
            )
            report.citations.append(citation)
            if support < SUPPORT_THRESHOLD:
                report.unsupported.append(citation)

    report.cited_labels = extract_labels(answer)
    return report
