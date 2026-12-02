"""The word "next" is not a thing a document has to contain.

The student asked "which exam is next" and was told the university
documents did not hold the answer -- while the exam schedule was in
the corpus with every date in it, and the retriever had put it second.

Two things stood in the way.

**The gate.**  The gate counts how much of the question's content words
the evidence covers, and it refused because "next" was in no passage.
But "next" says *when*, not *what*: no document ever says "next", and
the answer is found by comparing the dates in the document with the
date of the day.  So "next" is dropped from the content words, with
the question words -- the same rule, for the same reason.

**The rows.**  The schedule is filed as a heading -- the title and the
times -- and as rows: the dates, the courses and the rooms.  The
heading is short and it is full of the words the question uses, so it
won the cut on its own and the rows were left outside it.  So the rows
come in beside the heading.

Run this once; it is atomic per file.
"""

from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(
    r"C:\Users\Rasel-HR\.minimax-agent\projects\campus-pu"
)

TEXTPROC = ROOT / "campus_pu" / "textproc.py"
HYBRID = ROOT / "campus_pu" / "retrieval" / "hybrid.py"
ANSWERER = ROOT / "campus_pu" / "grounding" / "answerer.py"


# --- textproc.py: the words that say *when* ------------------------------

TEXTPROC_OLD = '''    give gives gave giving tell me
    """.split()
)
'''

TEXTPROC_NEW = '''    give gives gave giving tell me
    """.split()
)

#: Words that say **when** a thing is, rather than what it is.
#:
#: "Which exam is next?" is a question about exams and about the dates
#: they fall on -- and no document ever says "next".  The answer is
#: found by comparing the dates in the document with the date of the
#: day, so the word that says *when* is dropped before the coverage is
#: counted: the same rule as the question words, for the same reason.
#:
#: A drop of this kind is only safe because the date of the day is
#: given to the model as well.  Without it the question would be
#: answered with the wrong date, which is worse than a refusal.
ORDER_WORDS = frozenset(
    """
    next latest earliest upcoming soonest previous prior recent recently
    coming following nearest closest last first today tomorrow yesterday
    tonight now soon
    """.split()
)
'''


# --- hybrid.py: the gate drops them, and the rows come in ---------------

HYBRID_IMPORT_OLD = '''from ..textproc import (
    QUESTION_VERBS,
'''

HYBRID_IMPORT_NEW = '''from ..textproc import (
    ORDER_WORDS,
    QUESTION_VERBS,
'''

HYBRID_CONTENT_OLD = '''        content = [
            token
            for token in content
            if not bilingual.is_question_word(token)
            and token not in QUESTION_VERBS
        ]
'''

HYBRID_CONTENT_NEW = '''        content = [
            token
            for token in content
            if not bilingual.is_question_word(token)
            and token not in QUESTION_VERBS
            and token not in ORDER_WORDS
        ]
'''

HYBRID_HITS_OLD = '''        hits: list[SearchHit] = []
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
'''

HYBRID_HITS_NEW = '''        hits: list[SearchHit] = []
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
'''

HYBRID_HELPER_OLD = '''    def _index_embedding_identity(self) -> tuple[str, str]:
'''

HYBRID_HELPER_NEW = '''    def _rows_beside_the_headings(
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
        extra: list[SearchHit] = []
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
            extra.append(
                SearchHit(
                    chunk=chunk,
                    score=float(fused_by_index.get(best, 0.0)),
                    lexical_score=float(lexical_norm[best]),
                    dense_score=float(dense_scores[best]),
                    rank=hit.rank,
                )
            )
        if not extra:
            return hits
        return hits + extra

    def _index_embedding_identity(self) -> tuple[str, str]:
'''


# --- answerer.py: the rescue names the question's own words -------------

ANSWERER_IMPORT_OLD = '''from ..textproc import QUESTION_VERBS, content_tokens, snippet, stem, tokenize
'''

ANSWERER_IMPORT_NEW = '''from ..textproc import (
    ORDER_WORDS,
    QUESTION_VERBS,
    content_tokens,
    snippet,
    stem,
    tokenize,
)
'''

ANSWERER_TERMS_OLD = '''            if len(token) > 2 and token not in QUESTION_VERBS
'''

ANSWERER_TERMS_NEW = '''            if len(token) > 2
            and token not in QUESTION_VERBS
            and token not in ORDER_WORDS
'''


def splice(path: pathlib.Path, pairs: list[tuple[str, str]]) -> bool:
    """Apply the pairs to one file, or write nothing at all to it."""

    raw = path.read_bytes().decode("utf-8")
    crlf = "\r\n" in raw
    text = raw.replace("\r\n", "\n")
    for old, new in pairs:
        if text.count(old) != 1:
            print(f"  {path.name}: the text was not found ({old[:40]!r})")
            return False
        text = text.replace(old, new, 1)
    if crlf:
        text = text.replace("\n", "\r\n")
    path.write_bytes(text.encode("utf-8"))
    print(f"  {path.name}: done")
    return True


def main() -> int:
    if "_rows_beside_the_headings" in HYBRID.read_bytes().decode("utf-8"):
        print("already done")
        return 0
    print("the word 'next' is not a thing a document has to contain:")
    if not splice(TEXTPROC, [(TEXTPROC_OLD, TEXTPROC_NEW)]):
        return 1
    if not splice(
        HYBRID,
        [
            (HYBRID_IMPORT_OLD, HYBRID_IMPORT_NEW),
            (HYBRID_CONTENT_OLD, HYBRID_CONTENT_NEW),
            (HYBRID_HITS_OLD, HYBRID_HITS_NEW),
            (HYBRID_HELPER_OLD, HYBRID_HELPER_NEW),
        ],
    ):
        return 1
    if not splice(
        ANSWERER,
        [
            (ANSWERER_IMPORT_OLD, ANSWERER_IMPORT_NEW),
            (ANSWERER_TERMS_OLD, ANSWERER_TERMS_NEW),
        ],
    ):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
