"""Document and chunk data models.

Provenance is the whole point of this module: a chunk that cannot say which
document, which page and which section it came from is not allowed to be
cited, so every chunk carries that triple from the moment it is created.
"""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Any

#: The authorities that mean "this came from the university".  Everything
#: else -- a document the student uploaded, a correction they typed in --
#: is the student's own material.
#:
#: The distinction matters to the retrieval gate, because the *name* of
#: an official document is a label the corpus chose, while the name of
#: the student's own material is how the student refers to it.
OFFICIAL_AUTHORITIES = {"official", "university"}


@dataclass
class Document:
    """One source document in the corpus."""

    doc_id: str
    title: str
    path: str
    source_type: str = "txt"          # pdf | txt | md | html
    authority: str = "official"       # official | unofficial | student_note
    url: str | None = None
    publisher: str | None = None
    published: str | None = None
    retrieved_at: str = ""
    page_count: int = 0
    checksum: str = ""
    notes: str = ""
    alt_urls: list[str] = field(default_factory=list)
    #: The other names this same document is known by.
    #:
    #: Two files with the same content are one document, and one document
    #: can have two names: the student uploaded a file called "CSE Weekend
    #: FINAL Schedule - Fall 2026 (theory)" and an earlier file with the
    #: same bytes was called "LAB Exam routine CSE".  The word "theory"
    #: was in the name and in nothing else, so the de-duplication threw
    #: away the only way to find it -- "theory final" found the laboratory
    #: schedule instead, and the theory exam was nowhere in the answers.
    #:
    #: A name is not interchangeable with another name, even when the
    #: bytes are.  Both are kept, and both are searchable.
    alt_titles: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Document":
        known = {f for f in cls.__dataclass_fields__}  # type: ignore[attr-defined]
        return cls(**{k: v for k, v in data.items() if k in known})


@dataclass
class Chunk:
    """A retrievable unit of text with its provenance."""

    chunk_id: str
    doc_id: str
    title: str
    text: str
    ordinal: int = 0
    page: int | None = None
    section: str | None = None
    source_type: str = "txt"
    authority: str = "official"
    url: str | None = None
    alt_urls: list[str] = field(default_factory=list)
    #: The other names of the document this passage came from.
    alt_titles: list[str] = field(default_factory=list)
    tokens: list[str] = field(default_factory=list)

    @property
    def locator(self) -> str:
        """Human-readable location, e.g. 'University Calendar 2024, p. 12'."""

        bits: list[str] = []
        if self.title:
            bits.append(self.title)
        if self.section:
            bits.append(self.section)
        if self.page:
            bits.append(f"p. {self.page}")
        return ", ".join(bits) if bits else self.chunk_id

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Chunk":
        known = {f for f in cls.__dataclass_fields__}  # type: ignore[attr-defined]
        return cls(**{k: v for k, v in data.items() if k in known})


@dataclass
class SearchHit:
    """A retrieved chunk plus its scores."""

    chunk: Chunk
    score: float = 0.0
    lexical_score: float = 0.0
    dense_score: float = 0.0
    rank: int = 0
    #: How much of the question's content words the passage's **heading**
    #: covers, between 0 and 1.  It is what says whether the university
    #: filed this passage under a heading that is about the question.
    heading_coverage: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "chunk": self.chunk.to_dict(),
            "score": round(self.score, 6),
            "lexical_score": round(self.lexical_score, 6),
            "dense_score": round(self.dense_score, 6),
            "rank": self.rank,
            "heading_coverage": round(self.heading_coverage, 4),
            "locator": self.chunk.locator,
        }
