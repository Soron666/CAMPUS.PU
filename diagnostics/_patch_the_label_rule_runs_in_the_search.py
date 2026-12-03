"""The label's content has to be put in beside it from the search itself.

``_rows_beside_the_headings`` returns early when it finds no heading
without a section, and the label of a document usually **has** one --
the document's own title -- so the rule never ran.

The call moves out of that method and into the search, where the rows
are put in beside their headings.

Usage:
    python diagnostics/_patch_the_label_rule_runs_in_the_search.py
"""

from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
HYBRID = ROOT / "campus_pu" / "retrieval" / "hybrid.py"

NL = "\r\n"


def lines(*parts: str) -> str:
    """The parts as one CRLF block."""

    return NL.join(parts)


OLD = lines(
    "        # A **label** is not a passage either.  The first chunk of a",
    "        # document is sometimes the label of what follows: \"Final Exam",
    "        # Suggestion\" and the group it came from.  The label holds the",
    "        # words of the question, so it is found, and the list it names",
    "        # is in the chunks that follow -- and those come in beside it.",
    "        out = self._the_content_beside_a_label(out, seen, scored, lexical_norm, dense_scores)",
    "        return out",
)

NEW = lines(
    "        return out",
)

CALL_OLD = lines(
    "        hits = self._rows_beside_the_headings(hits, scored, lexical_norm, dense_scores)",
)

CALL_NEW = lines(
    "        hits = self._rows_beside_the_headings(hits, scored, lexical_norm, dense_scores)",
    "",
    "        # A **label** is not a passage either.  The first chunk of a",
    "        # document is sometimes the label of what follows: \"Final Exam",
    "        # Suggestion\" and the group it came from.  The label holds the",
    "        # words of the question, so it is found, and the list it names",
    "        # is in the chunks that follow -- and those come in beside it.",
    "        #",
    "        # It is done here and not inside the rule above, because that",
    "        # one gives up early when it finds no heading without a section",
    "        # -- and the label of a document usually has one: the",
    "        # document's own title.",
    "        hits = self._the_content_beside_a_label(",
    "            hits, scored, lexical_norm, dense_scores",
    "        )",
)

SIGNATURE_OLD = lines(
    "    def _the_content_beside_a_label(",
    "        self,",
    "        hits: list[SearchHit],",
    "        seen: set[str],",
    "        scored: list[tuple[float, int]],",
    "        lexical_norm: np.ndarray,",
    "        dense_scores: np.ndarray,",
    "    ) -> list[SearchHit]:",
)

SIGNATURE_NEW = lines(
    "    def _the_content_beside_a_label(",
    "        self,",
    "        hits: list[SearchHit],",
    "        scored: list[tuple[float, int]],",
    "        lexical_norm: np.ndarray,",
    "        dense_scores: np.ndarray,",
    "    ) -> list[SearchHit]:",
)


def splice(text: str, old: str, new: str, label: str) -> str:
    """Replace one block, or refuse the whole file."""

    if old not in text:
        raise SystemExit(f"the {label} is not in the file -- nothing was written")
    return text.replace(old, new, 1)


def main() -> int:
    source = HYBRID.read_text(encoding="utf-8", newline="")

    if "hits = self._the_content_beside_a_label(" in source:
        print("the rule already runs in the search")
        return 0

    patched = splice(source, OLD, NEW, "the rule inside the heading method")
    patched = splice(patched, CALL_OLD, CALL_NEW, "the search")
    patched = splice(patched, SIGNATURE_OLD, SIGNATURE_NEW, "the rule's signature")

    HYBRID.write_text(patched, encoding="utf-8", newline="")
    print("patched", HYBRID)
    return 0


if __name__ == "__main__":
    sys.exit(main())
