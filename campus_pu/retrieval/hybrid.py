"""Hybrid retrieval: BM25 + dense vectors, fused with Reciprocal Rank Fusion.

Why fusion rather than a weighted sum of raw scores
----------------------------------------------------
BM25 scores are unbounded and corpus-dependent; cosine similarity is bounded
in [-1, 1].  Adding them directly means the retriever's behaviour changes
whenever the corpus grows, and it makes the refusal threshold impossible to
calibrate.  Reciprocal Rank Fusion sidesteps both problems: it only needs
the *ordering* each retriever produces, so the two score scales never meet.

Fusion formula::

    RRF(d) = w_lex / (k + rank_lex(d)) + w_dense / (k + rank_dense(d))

Confidence, which is a separate quantity, is what the refusal gate reads.
It is a weighted blend of the two normalised scores and lives on a 0..1
scale, so a threshold on it means the same thing on every machine.
"""

from __future__ import annotations

import difflib
import re
import time
from dataclasses import dataclass, field
from typing import Any, Iterable

import numpy as np

from ..config import Settings
from ..corpus.models import OFFICIAL_AUTHORITIES, Chunk, SearchHit
from ..corpus.store import CorpusIndex
from .. import bilingual
from ..kinds import LAB, document_kind, question_kind
from ..spelling import Vocabulary
from ..textproc import (
    GENERIC_QUESTION_WORDS,
    ORDER_WORDS,
    QUESTION_VERBS,
    SYNONYMS_EN,
    content_tokens,
    is_bangla,
    stem,
    tokenize,
)
from .bm25 import BM25Index
from .dense import EmbeddingBackend, build_backend


#: How much of the question a passage's **heading** has to cover before
#: the heading counts as evidence that the passage is about the
#: question.
#:
#: Two thirds, and not less.  A heading that shares one word with a
#: two-word question is a coincidence more often than it is a sign:
#: "When is my final exam?" has a heading -- the Controller of
#: Examinations' contact page -- that covers the word "exam", and the
#: contact page was then put in front of the model, which answered the
#: question with "please contact the Controller of Examinations office".
#: Two thirds means both of a two-word question's words have to be in
#: the heading, and two of the three of a three-word one.
HEADING_COVERAGE = 0.66


def _the_first_chunk(chunk: Any) -> bool:
    """Is this the first chunk of its document?

    The ordinal of a chunk is a **number**, and the ordinal of the
    first chunk is the number zero.  So it is compared as a number:
    ``0 or ""`` is the empty string, and a check written that way
    never fires.
    """

    try:
        return int(getattr(chunk, "ordinal", 0)) == 0
    except (TypeError, ValueError):
        return False


#: How long a lead chunk may be and still be a **label** rather than a
#: body.  A chunk that says "Final Exam Suggestion" names the thing and
#: holds none of it; the list under it is in the chunks that follow.
_LABEL_CHARS = 300


#: The question a passage opens with, when it opens with one.
#:
#: The university publishes its questions and answers under the heading
#: "Frequently Asked Questions", and the section heading says nothing
#: about which question is in the passage.  The passage itself opens
#: with the question: "What documents are needed at the time of
#: admission for undergraduate programs?" -- which is *exactly* what a
#: student asking "what is the requirement for taking admission?" is
#: asking.
#:
#: So the question at the head of a passage counts as part of its
#: heading.  It is the university's own words for what the passage is
#: about.
_FAQ_QUESTION = re.compile(r"^\s*\d{0,3}\s*[.)]?\s*(?P<question>[A-Z][^?]{8,300}\?)")

#: How much of the passage's opening counts as part of its heading.
#:
#: **Only for a question-and-answer page.**  A page that opens with a
#: question is headed by that question *and* by the start of its
#: answer: "What documents are needed at the time of admission?
#: Required: One filled out Application Form..." -- and "required" is
#: the word the student asked for.
#:
#: It is tried on **every** passage and it is too permissive: "Notable
#: Alumni -- Department of Computer Science & Engineering, 1
#: distinguished graduates Mohammad Ashraful Islam CSE" covers two
#: thirds of the words in "Who is the chairman of the CSE department?",
#: so the alumni page became the passage the model was given, alone,
#: and the model -- shown nothing but the alumni page -- answered "I
#: could not find that in the Presidency University documents I have"
#: about the chairman.
#:
#: So the opening counts only where the passage *is* a question and its
#: answer, and not otherwise.  The heading is the name the university
#: filed the passage under, and that name is the question in that case.
LEAD_CHARS = 140


def heading_label(chunk: Chunk) -> str:
    """The name of the heading, for telling the model about it.

    The section, and the question the passage opens with when it opens
    with one -- and not the opening of the passage, which is a
    paragraph and not a name.
    """

    parts: list[str] = []
    section = (chunk.section or "").strip()
    if section:
        parts.append(section)
    match = _FAQ_QUESTION.match((chunk.text or "").strip())
    if match:
        question = match.group("question").strip()
        if question and question not in parts:
            parts.append(question)
    return " -- ".join(parts)


def heading_text(chunk: Chunk) -> str:
    """What the university filed this passage under.

    The section heading, the question the passage opens with when it
    opens with one, and the opening of the passage itself.
    """

    parts: list[str] = []
    section = (chunk.section or "").strip()
    if section:
        parts.append(section)
    text = (chunk.text or "").strip()
    match = _FAQ_QUESTION.match(text)
    if match:
        question = match.group("question").strip()
        if question and question not in parts:
            parts.append(question)
    if text and match:
        # Only a question-and-answer page is headed by the opening of
        # its answer; see LEAD_CHARS for why.
        lead = re.sub(r"\s+", " ", text[:LEAD_CHARS]).strip()
        if lead and lead not in parts:
            parts.append(lead)
    return " ".join(parts)


@dataclass
class SearchResult:
    """Everything the answering layer needs to know about a retrieval."""

    query: str
    hits: list[SearchHit] = field(default_factory=list)
    #: The passages whose **heading** matches the question's words --
    #: the passage the university filed under a heading that is about
    #: the question.  They are reported separately from the hits
    #: because they are shown to the model even when the fused score
    #: put them just outside the cut: a passage filed under "Required
    #: Documents at Time of Admission" is the answer to a question
    #: about the admission requirements, whatever the numbers say.
    heading_matches: list[SearchHit] = field(default_factory=list)
    confidence: float = 0.0
    lexical_confidence: float = 0.0
    dense_confidence: float = 0.0
    sufficient: bool = False
    reason: str = ""
    timings_ms: dict[str, float] = field(default_factory=dict)

    @property
    def best(self) -> SearchHit | None:
        return self.hits[0] if self.hits else None

    def to_dict(self) -> dict[str, Any]:
        return {
            "query": self.query,
            "confidence": round(self.confidence, 4),
            "lexical_confidence": round(self.lexical_confidence, 4),
            "dense_confidence": round(self.dense_confidence, 4),
            "sufficient": self.sufficient,
            "reason": self.reason,
            "timings_ms": {k: round(v, 2) for k, v in self.timings_ms.items()},
            "hits": [hit.to_dict() for hit in self.hits],
        }


def _spelling_variant(token: str, evidence_tokens: set[str]) -> bool:
    """Is this word in the evidence under a different spelling?

    The document says "Medical Center"; the student writes "medical
    centre".  Refusing the answer over the spelling would be refusing it
    for the wrong reason -- the evidence is right there, and the passage
    was found.  Only a near-identical word counts: the bar is on the
    meaning, not on the letter.

    The comparison is against words of a similar length only, so a long
    document does not turn this into a search over everything in it.

    **The bar rises as the word gets shorter.**  A short word has more
    near neighbours than a long one -- "grad" is close to "grade" and
    also to "grip" -- so a four-letter word is held to a tighter
    similarity than a seven-letter one, and a three-letter word to a
    tighter one still.  And a short word is exactly where the light
    stemmer leaves a fragment: the question says "grading" and the
    stemmer says "grad", while the document says "Grade" and its stem
    says "grade".  Without this, every question about a grading policy
    is refused for a letter.
    """

    if len(token) < 3:
        return False
    if len(token) >= 5:
        cutoff = 0.8
    elif len(token) == 4:
        cutoff = 0.88
    else:
        cutoff = 0.9
    nearby = {
        word
        for word in evidence_tokens
        # A variant is a *different* spelling.  The word itself is not
        # one, and the caller has already looked for it.
        if word != token and abs(len(word) - len(token)) <= 2
    }
    if not nearby:
        return False
    # 0.80 on a word of five letters or more means at most a letter or
    # two are out of place: "centre" against "center", "admission"
    # against "admissions".  Anything further apart is a different word
    # and the gate should still refuse.
    return bool(difflib.get_close_matches(token, nearby, n=1, cutoff=cutoff))


def word_covered(
    token: str,
    evidence_tokens: set[str],
    alternatives: Iterable[str] = (),
) -> bool:
    """Is this word of the question covered by the words of a passage?

    The word counts when the passage has it -- spelled the same way, or
    spelled a different way but obviously the same word.

    The *alternatives* are the words that stand for it in another
    language: "পরীক্ষা" is covered by a passage that says "exam" or
    "examination".  They are tried one at a time, and one of them being
    in the passage is enough.

    The rule lives here, in one place, because the gate and the
    student's-own-document fallback both have to judge a question the
    same way.  Two rules would give two answers.
    """

    if token in evidence_tokens or _spelling_variant(token, evidence_tokens):
        return True
    for word in alternatives:
        stemmed = stem(word)
        if stemmed in evidence_tokens or _spelling_variant(stemmed, evidence_tokens):
            return True
    # The English synonyms: "circular" is the word a student uses and
    # "notice" is the word the university publishes, and they are the
    # same thing.  Without this the question "what is the latest
    # circular on the university website?" was refused over a word --
    # with the notice sitting in the corpus.
    for word in SYNONYMS_EN.get(token, ()):
        stemmed = stem(word)
        if stemmed in evidence_tokens or _spelling_variant(stemmed, evidence_tokens):
            return True
    return False


def _coverage(
    content: list[str],
    hits: list[SearchHit],
    top_k: int,
    groups: dict[str, list[str]] | None = None,
) -> tuple[float, list[str]]:
    """Share of the question's content words the passages cover.

    A word the student spelled differently from the document still
    counts as covered: the document says "Medical Center" and the
    student writes "medical centre", and refusing the question over
    the spelling would be refusing it for the wrong reason.

    Two rules decide what counts as evidence.

    **The passage.**  That is the evidence, and for the student's own
    material the *name* of the document as well -- but only when the
    question is a reference to that document by name.  A student asks
    about "my lab exam routine" by the name they gave the file, and the
    rows of that document do not repeat the name in every row, so
    without the name the gate refuses a question the document answers,
    on the grounds that the rows do not happen to say "lab" and
    "exam".

    **The name is not a topic word.**  A document called "LAB Exam
    routine" does not answer "what is the exam centre", and a title
    that shares one word with the question must not carry it past the
    gate.  So the name counts only when it carries *most* of the
    question's meaning -- when the question is a reference to that
    material rather than a question about a subject the material
    happens to mention.  Measured on the 160-question benchmark, this
    leaves the refusal side exactly where it was: 112 of the 120
    answerable questions pass the gate, and 16 of the 40 unanswerable
    ones reach the model, the same as before the name was counted.

    The name of an *official* document is never counted.  It is a label
    the corpus chose, not the way the student refers to anything.

    **A word in another language.**  A Bangla question asks about
    "পরীক্ষার ফি", and the document says "exam fee".  The groups say
    which English words stand for which Bangla words, and a passage
    holding one of them covers the Bangla word.  The rule is per word,
    not per question: a passage that says "exam" covers "পরীক্ষা" but
    not "ফি", so a question about the exam *fee* is still refused by a
    passage that only ever mentions exams.  A Bangla word the groups
    do not know is covered only by that word itself -- in Bangla.
    """

    hits = hits[:top_k]
    wanted = set(content)
    if not wanted:
        return 1.0, []

    # The words every question about a university uses -- "what",
    # "when", "how", "much", "many" -- are not evidence that a
    # passage is about the question.  A question about the library
    # hours is not refused because the passage says "opens at nine"
    # and not "hours".  They are counted as covered so that the
    # coverage ratio measures the words that actually narrow the
    # question, not the words every question shares.
    generic = {word for word in wanted if word in GENERIC_QUESTION_WORDS}
    wanted = wanted - generic
    if not wanted:
        return 1.0, []
    covered = set(generic)

    # The evidence is the passage **and the heading it sits under**.
    #
    # The heading is counted for every document, and that is the point:
    # the section is a heading the university wrote on the page
    # ("Required Documents at Time of Admission", "Minimum Grade
    # Requirement", "Library Rules & Regulations"), and the model is
    # shown it -- :func:`campus_pu.grounding.answerer._source_body`
    # puts the section in front of the passage text.  A gate that
    # ignored it would be judging the question against less than the
    # model is given, and it refused questions the passages answered:
    # "What is the grading policy?" was refused for not covering
    # "grading", and the passage it refused was headed "Minimum Grade
    # Requirement".
    #
    # The *title* is still not counted for an official document: that
    # is a label the corpus chose ("Admissions", "Careers"), not
    # something the university wrote under the question.
    passage_tokens = set(
        tokenize(
            " ".join(
                f"{hit.chunk.section or ''} {hit.chunk.text}"
                for hit in hits
            )
        )
    )
    covered |= {
        token for token in wanted if word_covered(token, passage_tokens)
    }

    # The words that stand for a Bangla word in English.  They are
    # stemmed because the passage tokens are stemmed, and "fees" and
    # "fee" have to meet.
    if groups:
        for token in wanted:
            if token in covered:
                continue
            if word_covered(token, passage_tokens, groups.get(token, ())):
                covered.add(token)

    for hit in hits:
        chunk = hit.chunk
        authority = (getattr(chunk, "authority", "") or "").strip().lower()
        if authority in OFFICIAL_AUTHORITIES:
            continue
        name_tokens = set(tokenize(f"{chunk.title} {chunk.section or ''}"))
        named = {
            token
            for token in wanted
            if token in name_tokens or _spelling_variant(token, name_tokens)
        }
        # The name carries the question when it says most of it.
        if named and len(named) * 2 >= len(wanted):
            covered |= named

    missing = sorted(wanted - covered)
    return (len(wanted) - len(missing)) / len(wanted), missing


def coverage_ratio(content: list[str], hits: list[SearchHit], top_k: int = 6) -> float:
    """How much of the question the retrieved passages cover."""

    ratio, _missing = _coverage(content, hits, top_k)
    return ratio


def _surface_frequencies(chunks: Any) -> dict[str, int]:
    """How many passages each **word as written** is in.

    The passage's own text and its section heading.  The heading counts
    because it is a heading the university wrote on the page -- "Required
    Documents at Time of Admission" -- and the words in it are words a
    student uses.
    """

    counts: dict[str, int] = {}
    for chunk in chunks:
        words = set()
        for source in (chunk.text or "", chunk.section or ""):
            for word in re.findall(r"[A-Za-z]{3,}", source):
                words.add(word.lower())
        for word in words:
            counts[word] = counts.get(word, 0) + 1
    return counts


def _document_kinds(index: CorpusIndex) -> dict[str, str]:
    """The kind of schedule each document declares, by its own header.

    The university puts the title of a document at the top of it, and the
    first passages of a document carry it.  Two passages are read per
    document, because a title that is long enough to be its own
    paragraph is split away from the rows that follow it.

    A document that declares no kind -- every document that is not an
    exam schedule -- is simply absent from the map.  It is never
    guessed at, and it is never held against a question that names a
    kind.
    """

    kinds: dict[str, str] = {}
    seen: dict[str, int] = {}
    for chunk in index.chunks:
        count = seen.get(chunk.doc_id, 0)
        if count >= 2:
            continue
        seen[chunk.doc_id] = count + 1
        if chunk.doc_id in kinds:
            continue
        kind = document_kind(chunk.text or "")
        if kind:
            kinds[chunk.doc_id] = kind
    return kinds


_ACRONYM_DEFINITION_RE = re.compile(
    r"\b(?P<phrase>[A-Z][A-Za-z&-]*(?:\s+(?:(?:and|of|the|for|in|at|on)\s+)?[A-Z][A-Za-z&-]*)+)"
    r"\s*\((?P<acronym>[A-Z]{2,8})\)"
)
_ACRONYM_CONNECTORS = frozenset({"and", "of", "the", "for", "in", "at", "on"})


def _official_acronym_aliases(chunks: Iterable[Chunk]) -> dict[str, tuple[str, ...]]:
    """Read acronym expansions only from explicitly defining official text.

    A parenthetical initialism is accepted only when its letters match a
    suffix of the phrase's meaningful words (for example, CSE from
    "Computer Science and Engineering").  Supplied notes never create an
    official alias, and an expansion only widens retrieval/coverage.
    """

    aliases: dict[str, tuple[str, ...]] = {}
    for chunk in chunks:
        authority = (getattr(chunk, "authority", "") or "").strip().lower()
        if authority not in OFFICIAL_AUTHORITIES:
            continue
        for match in _ACRONYM_DEFINITION_RE.finditer(getattr(chunk, "text", "") or ""):
            words = re.findall(r"[A-Za-z]+", match.group("phrase"))
            acronym = match.group("acronym").lower()
            for start in range(len(words)):
                phrase_words = [
                    word for word in words[start:]
                    if word.lower() not in _ACRONYM_CONNECTORS
                ]
                initials = "".join(word[0] for word in phrase_words).lower()
                if len(phrase_words) > 1 and initials == acronym:
                    aliases.setdefault(acronym, tuple(stem(word) for word in phrase_words))
                    break
    return aliases


class HybridRetriever:
    """The retrieval stage of CAMPUS.PU."""

    def __init__(
        self,
        index: CorpusIndex,
        settings: Settings,
        *,
        backend: EmbeddingBackend | None = None,
    ) -> None:
        self.index = index
        self.settings = settings
        self.backend = backend

        self.bm25 = BM25Index.build(
            [chunk.tokens for chunk in index.chunks],
            k1=settings.bm25_k1,
            b=settings.bm25_b,
        )

        #: The words the index holds, with how many passages each one is
        #: in.  This is the vocabulary a misspelling is repaired
        #: against, and it is the index's own rather than a word list
        #: written by hand: a suggestion the corpus does not hold is
        #: not a suggestion, it is a guess that retrieves nothing.
        #:
        #: It is built from the words **as they are written** -- the
        #: passage text and the section heading -- and not from the
        #: index's stems.  A distance can only be measured between two
        #: things that are written the same way: "requirment" is one
        #: letter from "requirement" and three letters from the stem
        #: "require", so a vocabulary that held only the stem could
        #: never repair it.  The repair is stemmed again on its way
        #: into the query, so the index is still asked for a stem.
        self.vocabulary = Vocabulary(
            frequencies=_surface_frequencies(index.chunks)
        )

        # Only a phrase-defined acronym in an official passage may widen the query.
        self._official_acronyms = _official_acronym_aliases(index.chunks)

        self._matrix: np.ndarray | None = None
        #: The kind of schedule each document declares, read from its own
        #: header.  The university writes "LAB. FINAL Examination
        #: Schedule" at the top of the laboratory schedule and "FINAL
        #: Examination Schedule" at the top of the written one, and that
        #: word is the only thing that tells the two apart -- so the
        #: passages are told apart by it too.
        self.document_kinds = _document_kinds(index)
        #: Why the dense half was switched off, when it was.  Empty when it
        #: is running.  The reason is reported rather than swallowed: a
        #: half-disabled retrieval that says nothing looks like a working
        #: one that is simply worse.
        self.dense_disabled_reason: str = ""
        if index.embeddings is not None and len(index.embeddings):
            matrix = np.asarray(index.embeddings, dtype=np.float32)
            if matrix.shape[0] == len(index.chunks):
                norms = np.linalg.norm(matrix, axis=1, keepdims=True)
                norms[norms == 0] = 1.0
                self._matrix = matrix / norms

    # -- dense ----------------------------------------------------------
    def _rows_beside_the_headings(
        self,
        hits: list[SearchHit],
        scored: list[tuple[float, int]],
        lexical_norm: np.ndarray,
        dense_scores: np.ndarray,
    ) -> list[SearchHit]:
        """Put a document's rows in beside its heading.

        The heading of a document says what the document is; the rows
        say what is in it.  A question about a schedule is answered by
        the rows, and the heading alone -- short, and full of the words
        the question uses -- takes the cut on its own and leaves the
        rows outside it.

        One row per heading is added, and only for a document that has
        rows at all, so the cut grows by a little and not by a flood.
        """

        rows_by_document: dict[str, list[int]] = {}
        for index, chunk in enumerate(self.index.chunks):
            if chunk.section:
                rows_by_document.setdefault(chunk.doc_id, []).append(index)
        if not rows_by_document:
            return hits

        fused_by_index = dict(scored)
        seen = {hit.chunk.chunk_id for hit in hits}
        by_heading: dict[str, SearchHit] = {}
        for hit in hits:
            if hit.chunk.section:
                continue
            candidates = [
                index
                for index in rows_by_document.get(hit.chunk.doc_id, [])
                if self.index.chunks[index].chunk_id not in seen
            ]
            if not candidates:
                continue
            best = max(candidates, key=lambda index: fused_by_index.get(index, 0.0))
            chunk = self.index.chunks[best]
            seen.add(chunk.chunk_id)
            by_heading[hit.chunk.chunk_id] = SearchHit(
                chunk=chunk,
                score=float(fused_by_index.get(best, 0.0)),
                lexical_score=float(lexical_norm[best]),
                dense_score=float(dense_scores[best]),
                rank=hit.rank,
            )
        if not by_heading:
            return hits
        # The row goes **next to** its heading, not at the end of the
        # list.  The answering layer reads the first passages of the
        # list, and a row at the end of it is a row that is never read.
        out: list[SearchHit] = []
        for hit in hits:
            out.append(hit)
            row = by_heading.get(hit.chunk.chunk_id)
            if row is not None:
                out.append(row)
        return out

    def _the_content_beside_a_label(
        self,
        hits: list[SearchHit],
        scored: list[tuple[float, int]],
        lexical_norm: np.ndarray,
        dense_scores: np.ndarray,
    ) -> list[SearchHit]:
        """Put the content of a document in beside the label that names it.

        A lead chunk is a **label** when it is short: it names the thing
        and holds none of it.  The content is in the chunks that follow,
        and the answerer quotes them with the label.

        Only a few followers are added, and only for a small document, so
        that the cut grows by a little and not by a flood.
        """

        if not hits:
            return hits
        seen = {hit.chunk.chunk_id for hit in hits}
        followers_by_document: dict[str, list[int]] = {}
        for index, chunk in enumerate(self.index.chunks):
            if _the_first_chunk(chunk):
                continue
            followers_by_document.setdefault(chunk.doc_id, []).append(index)
        if not followers_by_document:
            return hits

        fused_by_index = dict(scored)
        added: dict[str, list[SearchHit]] = {}
        for hit in hits:
            chunk = hit.chunk
            if not _the_first_chunk(chunk):
                continue
            # A lead that carries a body of its own is not a label.
            if len(chunk.text or "") >= _LABEL_CHARS:
                continue
            candidates = [
                index
                for index in followers_by_document.get(chunk.doc_id, [])
                if self.index.chunks[index].chunk_id not in seen
            ][:4]
            if not candidates:
                continue
            rows: list[SearchHit] = []
            for index in candidates:
                seen.add(self.index.chunks[index].chunk_id)
                rows.append(
                    SearchHit(
                        chunk=self.index.chunks[index],
                        score=float(fused_by_index.get(index, 0.0)),
                        lexical_score=float(lexical_norm[index]),
                        dense_score=float(dense_scores[index]),
                        rank=hit.rank,
                    )
                )
            added[chunk.chunk_id] = rows
        if not added:
            return hits
        out: list[SearchHit] = []
        for hit in hits:
            out.append(hit)
            out.extend(added.get(hit.chunk.chunk_id, []))
        return out

    def _index_embedding_identity(self) -> tuple[str, str]:
        """The backend and model the stored vectors were built with.

        The index keeps its build stamp in the manifest, and the stamp is
        the only honest way to know what the stored vectors are.
        """

        manifest = getattr(self.index, "manifest", None) or {}
        backend = str(manifest.get("embedding_backend", "") or "")
        model = str(manifest.get("embedding_model", "") or "")
        return backend, model

    def _backend_matches_index(self, backend: EmbeddingBackend) -> bool:
        """Can this backend compare a query with the stored vectors?

        Vectors from two different models are not comparable, and nothing
        downstream can tell the difference: the cosine of a hash vector
        against a fastembed vector is a number, it is just noise.  The
        widths often match -- the hash fallback is deliberately the same
        width as the model it replaces -- so a shape check does not catch
        it, and the noise then competes in the fusion exactly like a real
        score does.

        Measured on the shipped index with fastembed not installed: the
        retrieval hit rate fell from 0.925 to 0.792 and three questions
        passed the grounding gate with answers that did not contain the
        answer.  So the comparison is refused instead, and the dense half
        is switched off rather than fed noise.
        """

        index_backend, index_model = self._index_embedding_identity()
        if not index_backend:
            # Nothing to compare against: an index built by hand, or one
            # whose stamp was lost.  Keep the old behaviour rather than
            # disabling a half of the retrieval on a guess.
            return True

        # The stamp can read "fastembed (failed: RuntimeError)" when the
        # build fell over, so only the leading name is compared.
        name = index_backend.split(" (")[0].strip().lower()
        if name != str(getattr(backend, "name", "")).strip().lower():
            return False

        # The same backend with a different model is a different vector
        # space, so the model has to match as well.
        backend_model = str(getattr(backend, "model", "") or "")
        if index_model and backend_model and index_model != backend_model:
            return False
        return True

    def _ensure_backend(self) -> EmbeddingBackend | None:
        if self._matrix is None:
            return None
        if self.backend is None:
            try:
                self.backend = build_backend(self.settings)
            except Exception:
                self.backend = None
        if self.backend is not None and not self._backend_matches_index(self.backend):
            self.dense_disabled_reason = (
                "the index was built with "
                f"{self._index_embedding_identity()[0] or 'another backend'} "
                f"({self._index_embedding_identity()[1] or 'n/a'}), and this machine "
                f"has {self.backend.name} ({self.backend.model or 'n/a'}) -- "
                "the two cannot be compared, so the dense half is off"
            )
            self.backend = None
        return self.backend

    def _dense_can_read(self, query: str, backend: object | None) -> bool:
        """Can the embedding model judge this query's script?

        The default model is ``BAAI/bge-small-en-v1.5`` -- an English model.
        Handed a Bangla sentence it returns a vector that means nothing,
        and that vector then competes for the fusion exactly like a real
        one.  The multilingual model on the 16 GB tier can read both, and
        for it this returns True.
        """

        if not is_bangla(query):
            return True
        model = str(getattr(backend, "model", "") or self.settings.embedding_model or "").lower()
        if not model:
            return True
        return not ("-en" in model or "english" in model)

    # -- search ---------------------------------------------------------
    def search(
        self,
        query: str,
        top_k: int | None = None,
        *,
        gate_query: str | None = None,
        min_coverage: float | None = None,
        gate_groups: dict[str, list[str]] | None = None,
    ) -> SearchResult:
        """Retrieve evidence for ``query`` and decide whether it is enough.

        ``gate_query`` is the question the *gate* should judge, when it is
        not the one that was retrieved for.  It exists for follow-up
        questions: the retrieval query may be widened with the subject of
        the previous turn, but the student is still asking about the
        words in front of them, and widening the search must not make the
        gate more forgiving about those words.

        ``gate_groups`` says which English words stand for which of the
        gate's words.  It is how a Bangla question is judged against an
        English corpus: the passage has to hold the English equivalent
        of the Bangla word, word by word, and not merely something that
        looks like an answer.

        ``min_coverage`` overrides the share of the question's content
        words the evidence must contain.  It is used by the widened
        search only, where a slightly stricter bar is worth paying for.
        """

        top_k = top_k or self.settings.top_k_final
        started = time.perf_counter()

        tokens = tokenize(query)
        content = content_tokens(gate_query if gate_query is not None else query)
        # A question word says how the question is put, not what it is
        # about.  The English side gets this from the stopword list --
        # "what" and "how" never reach the content -- and the Bangla
        # side has to be told the same rule, or a question that asks
        # "how much" is refused by a passage that never says "how
        # much".  That refusal has nothing to do with whether the
        # corpus holds the answer.
        #
        # The same goes for a word that says how the question is put in
        # its verb: "what happens if I fail a course?" is a question
        # about failing a course, and no document says "happen".
        content = [
            token
            for token in content
            if not bilingual.is_question_word(token)
            and token not in QUESTION_VERBS
            and token not in ORDER_WORDS
        ]

        # --- lexical ---
        # A word the student spelled differently scores nothing here:
        # BM25 can only score a term the index holds, and "scheuled" is
        # not in it.  The question is therefore widened with the corpus
        # word it was probably meant to be, so the passage that holds
        # the answer is found at all.
        #
        # The widening is for the *retrieval* only.  The gate below
        # still judges the words the student actually used, so a
        # misspelling cannot make the gate more forgiving about the
        # question: the passage has to hold the answer to the question
        # as it was asked.
        expanded = self.vocabulary.expand(tokens)
        effective_groups = {
            key: list(values) for key, values in (gate_groups or {}).items()
        }
        for token in tokens:
            alias = self._official_acronyms.get(token.lower())
            if not alias:
                continue
            values = effective_groups.setdefault(token.lower(), [])
            for word in alias:
                if word not in values:
                    values.append(word)
                if word not in expanded:
                    expanded.append(word)

        # The search carries the words the **university** uses for the
        # words the **student** uses.
        #
        # A student asks for the "latest circular" and the university
        # publishes a "Notice".  The gate already knows they are the
        # same word -- that is what the synonym list is for -- but the
        # *search* was still looking for the word "circular", and the
        # passage was found by the dense channel alone or not at all.
        # The synonym is added to the query, not to the gate: the gate
        # still judges the student's words.
        for token in tokens:
            for word in SYNONYMS_EN.get(token, ()):
                stemmed = stem(word)
                if stemmed not in expanded:
                    expanded.append(stemmed)
        bm25_scores = self.bm25.score(expanded)
        max_lexical = float(bm25_scores.max()) if bm25_scores.size else 0.0
        lexical_norm = bm25_scores / max_lexical if max_lexical > 0 else bm25_scores

        lexical_top = np.argsort(-lexical_norm)[: self.settings.top_k_lexical]
        lexical_rank: dict[int, int] = {}
        for position, doc_index in enumerate(lexical_top):
            lexical_rank[int(doc_index)] = position + 1

        timings = {"bm25": (time.perf_counter() - started) * 1000}

        # --- dense ---
        dense_scores = np.zeros(len(self.index.chunks), dtype=np.float32)
        dense_rank: dict[int, int] = {}
        backend = self._ensure_backend()
        if backend is not None and self._matrix is not None and self._matrix.size:
            dense_started = time.perf_counter()
            query_vector = backend.embed_one(query).reshape(1, -1)
            if query_vector.shape[1] == self._matrix.shape[1]:
                similarity = (self._matrix @ query_vector.T).reshape(-1)
                dense_scores = np.clip(similarity, 0.0, 1.0)
                order = np.argsort(-dense_scores)[: self.settings.top_k_dense]
                for position, doc_index in enumerate(order):
                    if dense_scores[doc_index] > 0:
                        dense_rank[int(doc_index)] = position + 1
            timings["dense"] = (time.perf_counter() - dense_started) * 1000

        # --- heading ---
        #
        # The third channel.  A passage on the university's own website
        # sits under a heading the university wrote: "Required Documents
        # at Time of Admission", "Tuition Fees & Waiver", "Minimum Grade
        # Requirement".  That heading says what the passage is *about*,
        # and it says it more plainly than anything in the body does.
        #
        # It matters because the body of a passage is often a list of
        # names and numbers -- "Photo copies of SSC Academic Transcript,
        # Certificate; Two copies of passport-size photograph" -- and a
        # question about the admission requirements shares almost no
        # words with it.  The heading shares two of the three.  So the
        # passage the university filed under "Required Documents at Time
        # of Admission" was ranked below a careers page whose heading
        # said "Requirements" and whose job advertisements happened to
        # mention CSE.
        #
        # The channel only ever *re-ranks*: a heading that covers half
        # or more of the question's content words earns a place in it,
        # and a passage with no heading, or a heading that shares
        # nothing, is not in it at all.
        heading_scores = np.zeros(len(self.index.chunks), dtype=np.float32)
        if content:
            for position, chunk in enumerate(self.index.chunks):
                heading = heading_text(chunk)
                if not heading:
                    continue
                heading_tokens = set(tokenize(heading))
                covered = 0
                for token in content:
                    if word_covered(token, heading_tokens):
                        covered += 1
                        continue
                    # A word the student spelled differently still has a
                    # heading: "requirment" is one letter from
                    # "requirement", and the heading says "Required".
                    # The repair is the corpus's own vocabulary doing
                    # the work -- a suggestion the index does not hold
                    # is not a suggestion, it is a guess.
                    repaired = self.vocabulary.repair(token)
                    if repaired and repaired != token:
                        if word_covered(stem(repaired), heading_tokens):
                            covered += 1
                if covered:
                    heading_scores[position] = covered / len(content)

        heading_candidates = [
            position
            for position in range(len(self.index.chunks))
            if heading_scores[position] >= HEADING_COVERAGE
            # The heading channel **reorders** the passages; it does not
            # add any.  A passage that was in neither the lexical nor
            # the dense list is not evidence, however well its heading
            # matches -- letting it in widened the gate and let three
            # more unanswerable questions through.
            and (position in lexical_rank or position in dense_rank)
        ]
        # The best heading first; a tie is broken by the lexical score,
        # so the channel keeps the order the other channels agree on.
        heading_candidates.sort(
            key=lambda position: (-heading_scores[position], -lexical_norm[position])
        )
        heading_rank: dict[int, int] = {}
        for position, doc_index in enumerate(heading_candidates):
            heading_rank[doc_index] = position + 1

        # --- fusion ---
        k = self.settings.rrf_k
        w_lex = self.settings.lexical_weight
        w_dense = self.settings.dense_weight
        w_head = self.settings.heading_weight
        w_kind = self.settings.kind_weight

        # A channel that cannot read the script gets no vote.  The default
        # embedding model is English-only, so for a Bangla query it returns
        # a vector that means nothing -- and it was out-voting a perfect
        # lexical match: the notice pages won the fusion on dense noise
        # while the one passage that actually held the answer lost.  When
        # the model cannot read the query, the lexical channel carries the
        # whole weight.
        dense_usable = self._dense_can_read(query, backend)
        if not dense_usable:
            w_lex, w_dense = 1.0, 0.0

        # The kind of schedule the question is about.  The university
        # publishes two exam schedules for the same programme -- the
        # laboratory one and the written (theory) one -- and they say
        # almost the same words, so the words of the question match
        # both.  The word that tells them apart is in the corpus itself:
        # "LAB" is written into the header of the laboratory schedule.
        #
        # So a question that says "lab" asks for the laboratory
        # schedule and a question that says "theory" or "final" asks for
        # the written one, and the passages of the other schedule are
        # not evidence for it.  They used to be handed to the model
        # together, and the model answered a theory question with the
        # LAB date, the LAB room and the LAB teacher -- right words,
        # wrong schedule.
        wanted_kind = question_kind(query)
        kind_term = w_kind / (k + 1) if wanted_kind else 0.0

        candidates = set(lexical_rank) | set(dense_rank) | set(heading_rank)
        scored: list[tuple[float, int]] = []
        for doc_index in candidates:
            fused = 0.0
            if doc_index in lexical_rank:
                fused += w_lex / (k + lexical_rank[doc_index])
            if doc_index in dense_rank:
                fused += w_dense / (k + dense_rank[doc_index])
            if doc_index in heading_rank:
                fused += w_head / (k + heading_rank[doc_index])
            if kind_term:
                kind = self.document_kinds.get(self.index.chunks[doc_index].doc_id)
                if kind == wanted_kind:
                    fused += kind_term
                elif kind is not None:
                    # The other schedule.  Its passages are pushed down,
                    # not thrown away: a question about the laboratory
                    # exam that mentions the final one still has to be
                    # able to find the laboratory rows.
                    fused -= kind_term
            scored.append((fused, doc_index))

        scored.sort(key=lambda item: item[0], reverse=True)

        hits: list[SearchHit] = []
        for rank, (fused, doc_index) in enumerate(scored[:top_k], start=1):
            chunk = self.index.chunks[doc_index]
            hits.append(
                SearchHit(
                    chunk=chunk,
                    score=float(fused),
                    lexical_score=float(lexical_norm[doc_index]),
                    dense_score=float(dense_scores[doc_index]),
                    rank=rank,
                )
            )

        # A document's heading is not the document.
        #
        # A schedule is filed as a heading -- the title and the times --
        # and as rows: the dates, the courses and the rooms.  The
        # heading is short and it is full of the words the question
        # uses ("final examination schedule"), so it wins the cut on its
        # own and the rows are left outside it.  The model is then shown
        # a title and asked for a date, and it says that the documents
        # do not hold one -- while the rows are sitting in the index
        # with every date in them.
        #
        # So the rows come in beside the heading: the heading still says
        # what the document is, and the rows say what is in it.
        hits = self._rows_beside_the_headings(hits, scored, lexical_norm, dense_scores)

        # A **label** is not a passage either.  The first chunk of a
        # document is sometimes the label of what follows: "Final Exam
        # Suggestion" and the group it came from.  The label holds the
        # words of the question, so it is found, and the list it names
        # is in the chunks that follow -- and those come in beside it.
        #
        # It is done here and not inside the rule above, because that
        # one gives up early when it finds no heading without a section
        # -- and the label of a document usually has one: the
        # document's own title.
        hits = self._the_content_beside_a_label(
            hits, scored, lexical_norm, dense_scores
        )

        # The passages of the *other* schedule are not evidence for this
        # question, and they are taken out of the cut rather than left
        # in it.
        #
        # They used to be handed to the model together with the right
        # ones: the laboratory schedule and the written schedule say
        # almost the same words, so both matched, and the model was
        # shown the laboratory rows while it answered a theory
        # question.  It picked them -- they carry more detail, and they
        # carried the courses the student is registered for -- and the
        # student was told the laboratory date.
        #
        # The passages are only taken out when the question names a
        # kind *and* the corpus has a passage of that kind: a question
        # that names a kind the corpus does not have is answered by the
        # corpus it does have, not by nothing.
        if wanted_kind:
            kinds = self.document_kinds
            if any(
                kinds.get(hit.chunk.doc_id) == wanted_kind for hit in hits
            ):
                hits = [
                    hit
                    for hit in hits
                    if kinds.get(hit.chunk.doc_id) in (None, wanted_kind)
                ]

        # The passages whose heading matches the question, whether or not
        # the fused score put them inside the cut.  They are reported
        # here so that the answering layer can put one of them in front
        # of the model: the passage the university filed under "Required
        # Documents at Time of Admission" is the answer to a question
        # about the admission requirements, and a careers page headed
        # "Requirements" is not.
        heading_matches: list[SearchHit] = []
        fused_by_index = dict(scored)
        for doc_index in heading_candidates:
            chunk = self.index.chunks[doc_index]
            if wanted_kind and self.document_kinds.get(chunk.doc_id) not in (
                None,
                wanted_kind,
            ):
                continue
            heading_matches.append(
                SearchHit(
                    chunk=chunk,
                    score=float(fused_by_index.get(doc_index, 0.0)),
                    lexical_score=float(lexical_norm[doc_index]),
                    dense_score=float(dense_scores[doc_index]),
                    rank=heading_rank[doc_index],
                    heading_coverage=float(heading_scores[doc_index]),
                )
            )

        # --- confidence and the refusal gate ---
        lexical_confidence = float(lexical_norm.max()) if lexical_norm.size else 0.0
        dense_confidence = float(dense_scores.max()) if dense_scores.size else 0.0
        # The confidence is the best **evidence**, and it is taken over
        # every passage rather than from the first one.
        #
        # The heading channel reorders the passages, and the first
        # passage is no longer the one with the best evidence: it is
        # the one the university filed under the matching heading.  A
        # heading is not evidence of *how well* a passage matches the
        # question -- it is evidence of *what the passage is about* --
        # so it must not be allowed to move the gate's own measure.
        #
        # When it was, the gate opened on two more unanswerable
        # questions and closed on one more answerable one, for no reason
        # that had anything to do with the evidence.
        if hits:
            confidence = max(
                w_lex * hit.lexical_score + w_dense * hit.dense_score
                for hit in hits
            )
        else:
            confidence = 0.0

        sufficient, reason = self._judge(
            confidence=confidence,
            lexical_confidence=lexical_confidence,
            dense_confidence=dense_confidence,
            content=content,
            hits=hits,
            min_coverage=min_coverage,
            groups=effective_groups,
        )

        timings["total"] = (time.perf_counter() - started) * 1000

        return SearchResult(
            query=query,
            hits=hits,
            heading_matches=heading_matches,
            confidence=confidence,
            lexical_confidence=lexical_confidence,
            dense_confidence=dense_confidence,
            sufficient=sufficient,
            reason=reason,
            timings_ms=timings,
        )

    def _judge(
        self,
        *,
        confidence: float,
        lexical_confidence: float,
        dense_confidence: float,
        content: list[str],
        hits: list[SearchHit],
        min_coverage: float | None = None,
        groups: dict[str, list[str]] | None = None,
    ) -> tuple[bool, str]:
        """Decide whether the retrieved evidence supports an answer.

        Three independent conditions must hold.  Requiring all three is
        deliberately strict: the cost of a wrong answer to a student
        ("the credit is 4.5" when the corpus says 3.0) is much higher than
        the cost of an unnecessary refusal.
        """

        if not hits:
            return False, "The corpus is empty, so there is nothing to ground an answer in."

        if confidence < self.settings.refuse_threshold:
            return False, (
                f"The best supporting passage scored {confidence:.2f}, below the "
                f"{self.settings.refuse_threshold:.2f} grounding threshold."
            )

        if lexical_confidence < self.settings.refuse_min_lexical:
            return False, (
                "No passage in the corpus shares the key terms of the question, "
                "so any answer would be a guess."
            )

        # Every content word of the question must appear somewhere in the
        # evidence, or at least most of them must.  A question about the
        # "exam fee" is not answered by a passage that never mentions fees.
        required = (
            self.settings.refuse_min_coverage if min_coverage is None else min_coverage
        )
        # The evidence is the passage itself.  A word the student spelled
        # differently from the document still counts as covered.
        if content:
            ratio, missing = _coverage(
                content, hits, self.settings.top_k_final, groups
            )
            # A high-confidence retrieval is allowed a little less
            # coverage than an ordinary one.  The best passage already
            # speaks to the question -- the gate opened on it -- and a
            # single narrow term that the passage answers in another
            # form ("timing" answered by "opens at nine") should not
            # close the gate on its own.  The threshold moves by at most
            # a tenth, so a weak retrieval still has to earn its answer.
            effective = required
            if confidence >= 0.8 and len(missing) <= 1:
                effective = max(0.0, required - 0.1)
            if ratio < effective:
                return False, (
                    "The corpus passages do not cover the key terms of the "
                    f"question ({', '.join(missing[:6])})."
                )

        return True, "The corpus contains passages that support an answer."

    # -- debugging ------------------------------------------------------
    def explain(self, query: str, doc_index: int) -> dict[str, Any]:
        """Per-term BM25 breakdown for one chunk -- used by the CLI."""

        tokens = tokenize(query)
        return {
            "chunk_id": self.index.chunks[doc_index].chunk_id
            if doc_index < len(self.index.chunks)
            else "",
            "terms": self.bm25.explain(tokens, doc_index),
        }

    def stats(self) -> dict[str, Any]:
        return {
            "chunks": len(self.index.chunks),
            "documents": len(self.index.documents),
            "vocabulary": len(self.bm25.postings),
            "avg_chunk_tokens": round(self.bm25.avgdl, 1),
            "has_dense_vectors": self._matrix is not None,
            "embedding_backend": self.backend.name if self.backend else "none",
        }
