"""The benchmark: the question set and its file format.

A benchmark question is a JSON object::

    {
      "id": "A001",
      "question": "What is the credit distribution of CSE322?",
      "answerable": true,
      "category": "course",
      "language": "en",
      "expected_keywords": ["3.0", "credit"],
      "expected_documents": ["CSE322 Assignment 2"],
      "keyword_alternatives": {"3.0": ["3"]}
    }

Rules the set follows, and the runner enforces:

* An **answerable** question must name the facts a correct answer has to
  contain (``expected_keywords``) and, where the fact comes from one
  document, that document (``expected_documents``).  Without them the
  question cannot be scored.
* An **unanswerable** question must not be answerable from the corpus.
  The runner checks this by asking whether any retrieved passage comes
  from an ``expected_documents`` entry, and reports any unanswerable
  question that turned out to be answerable as a defect in the benchmark
  rather than as a success for the system.
* ``keyword_alternatives`` maps an expected keyword to other surface forms
  of the *same* fact that the corpus states in a different script or
  notation -- a Bangla question answered in English, a phone number written
  with or without its separator.  A keyword counts as recalled when the
  canonical form or any alternative is present.  The canonical form is
  always the corpus-verified one; the alternatives are the same fact, not a
  weaker test.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

DEFAULT_QUESTIONS_PATH = Path(__file__).resolve().parent.parent.parent / "benchmark" / "questions.json"

CATEGORIES = (
    "admission",
    "academics",
    "course",
    "faculty",
    "facilities",
    "examination",
    "fees",
    "general",
)


@dataclass
class BenchmarkQuestion:
    """One benchmark item."""

    id: str
    question: str
    answerable: bool = True
    category: str = "general"
    language: str = "en"
    expected_keywords: list[str] = field(default_factory=list)
    expected_documents: list[str] = field(default_factory=list)
    keyword_alternatives: dict[str, list[str]] = field(default_factory=dict)
    notes: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "question": self.question,
            "answerable": self.answerable,
            "category": self.category,
            "language": self.language,
            "expected_keywords": self.expected_keywords,
            "expected_documents": self.expected_documents,
            "keyword_alternatives": self.keyword_alternatives,
            "notes": self.notes,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "BenchmarkQuestion":
        alternatives = data.get("keyword_alternatives", {}) or {}
        return cls(
            id=str(data.get("id", "")),
            question=str(data.get("question", "")),
            answerable=bool(data.get("answerable", True)),
            category=str(data.get("category", "general")),
            language=str(data.get("language", "en")),
            expected_keywords=list(data.get("expected_keywords", []) or []),
            expected_documents=list(data.get("expected_documents", []) or []),
            keyword_alternatives={
                str(key): [str(v) for v in values]
                for key, values in alternatives.items()
            },
            notes=str(data.get("notes", "")),
        )


def load_benchmark(path: Path | str | None = None) -> list[BenchmarkQuestion]:
    """Read the benchmark file.

    Accepts either a list of questions or an object with a ``questions``
    key, so the file can carry metadata alongside the questions.
    """

    target = Path(path) if path else DEFAULT_QUESTIONS_PATH
    if not target.exists():
        raise FileNotFoundError(
            f"No benchmark file at {target}. Build one with scripts/build_benchmark.py "
            f"or pass --questions."
        )

    payload = json.loads(target.read_text(encoding="utf-8"))
    rows = payload.get("questions", payload) if isinstance(payload, dict) else payload
    if not isinstance(rows, list):
        raise ValueError(f"{target} does not contain a list of questions")

    return [BenchmarkQuestion.from_dict(row) for row in rows]


def save_benchmark(questions: list[BenchmarkQuestion], path: Path | str) -> Path:
    """Write the benchmark file, with a small header describing it."""

    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)

    answerable = sum(1 for q in questions if q.answerable)
    payload = {
        "name": "CAMPUS.PU benchmark",
        "version": "1.0",
        "description": (
            "Questions written against the frozen CAMPUS.PU corpus.  Answerable "
            "questions name the facts a correct answer must contain; unanswerable "
            "questions are outside the corpus by construction."
        ),
        "counts": {
            "total": len(questions),
            "answerable": answerable,
            "unanswerable": len(questions) - answerable,
        },
        "questions": [q.to_dict() for q in questions],
    }
    target.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return target
