"""Boilerplate removal.

Every page of a university website repeats the same contact bar, the same
menu, and the same footer.  Left in, that chrome dominates the index: a
question about the library would retrieve twenty pages that all happen to
mention "Apply Now" and "Student Portal" in their header.

The filter is the classic one: a block of text that appears in several
different documents is site furniture, not content.  The first document
that contains a block keeps it, so a fact that genuinely belongs to many
pages -- the university's address, say -- survives once in the corpus
instead of seventy-five times.
"""

from __future__ import annotations

import re
from collections import defaultdict
from typing import Iterable

_WHITESPACE = re.compile(r"\s+")


def _key(text: str) -> str:
    """A comparable form of a block, so trivial differences still match."""

    return _WHITESPACE.sub(" ", (text or "").strip().lower())


def is_boilerplate_candidate(text: str, *, min_length: int = 12) -> bool:
    """Whether a block is long enough to be a real block of content.

    A very short block is usually a menu item, and those are furniture.
    But a short block that carries a number is data -- "26+" next to
    "Faculty Members" is a fact about the department, and deleting it
    because it is short would delete the answer to the question.
    """

    stripped = (text or "").strip()
    if len(stripped) >= min_length:
        return False
    if any(ch.isdigit() for ch in stripped):
        return False
    return True


def filter_boilerplate(
    documents: list[list[str]],
    *,
    repeat_threshold: int = 3,
) -> tuple[list[list[int]], dict[str, int]]:
    """Drop blocks that repeat across documents.

    Parameters
    ----------
    documents:
        One list of blocks per document.
    repeat_threshold:
        A block that has already appeared in this many earlier documents
        is considered furniture.  The first occurrence is always kept.

    Returns
    -------
    (kept_indices, stats)
        The indices of the surviving blocks in each document.  Indices are
        returned rather than the text itself so the caller can keep the
        original block objects -- and with them the page and section they
        came from.
    """

    seen: dict[str, int] = defaultdict(int)
    kept_indices: list[list[int]] = []
    removed = 0
    kept = 0

    for blocks in documents:
        survivors: list[int] = []
        for position, block in enumerate(blocks):
            stripped = block.strip()
            if not stripped:
                continue
            key = _key(stripped)
            if is_boilerplate_candidate(stripped):
                # A one-word menu item: always furniture, but keep the
                # first sighting so nothing disappears entirely.
                if seen[key] >= 1:
                    removed += 1
                    continue
                seen[key] += 1
                survivors.append(position)
                kept += 1
                continue
            if seen[key] >= repeat_threshold:
                removed += 1
                continue
            seen[key] += 1
            survivors.append(position)
            kept += 1
        kept_indices.append(survivors)

    stats = {"removed": removed, "kept": kept, "distinct_blocks": len(seen)}
    return kept_indices, stats


def split_blocks(text: str) -> list[str]:
    """Split a document's text into candidate blocks."""

    parts = re.split(r"\n\s*\n", text or "")
    return [part.strip() for part in parts if part.strip()]


def join_blocks(blocks: Iterable[str]) -> str:
    return "\n\n".join(block for block in blocks if block.strip())
