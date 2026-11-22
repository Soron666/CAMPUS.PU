"""Document and chunk data models.

Provenance is the whole point of this module: a chunk that cannot say which
document, which page and which section it came from is not allowed to be
cited, so every chunk carries that triple from the moment it is created.
"""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Any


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

    def to_dict(self) -> dict[str, Any]:
        return {
            "chunk": self.chunk.to_dict(),
            "score": round(self.score, 6),
            "lexical_score": round(self.lexical_score, 6),
            "dense_score": round(self.dense_score, 6),
            "rank": self.rank,
            "locator": self.chunk.locator,
        }
