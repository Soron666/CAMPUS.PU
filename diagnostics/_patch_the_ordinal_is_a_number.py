"""The ordinal of a chunk is a number, and zero is not an empty string.

The rule looked for a chunk whose ordinal was "0" with::

    str(getattr(chunk, "ordinal", "") or "") == "0"

and the ordinal of the first chunk of a document is the **number**
zero -- and ``0 or ""`` is the empty string, so the rule never fired
and the content of a label never came in beside it.

Usage:
    python diagnostics/_patch_the_ordinal_is_a_number.py
"""

from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
HYBRID = ROOT / "campus_pu" / "retrieval" / "hybrid.py"
ANSWERER = ROOT / "campus_pu" / "grounding" / "answerer.py"

NL = "\r\n"


def lines(*parts: str) -> str:
    """The parts as one CRLF block."""

    return NL.join(parts)


HELPER = lines(
    "def _the_first_chunk(chunk: Any) -> bool:",
    '    """Is this the first chunk of its document?',
    "",
    "    The ordinal of a chunk is a **number**, and the ordinal of the",
    "    first chunk is the number zero.  So it is compared as a number:",
    "    ``0 or \"\"`` is the empty string, and a check written that way",
    "    never fires.",
    '    """',
    "",
    "    try:",
    "        return int(getattr(chunk, \"ordinal\", 0)) == 0",
    "    except (TypeError, ValueError):",
    "        return False",
)

HYBRID_OLD = lines(
    '        followers_by_document: dict[str, list[int]] = {}',
    "        for index, chunk in enumerate(self.index.chunks):",
    '            if str(getattr(chunk, "ordinal", "") or "") == "0":',
    "                continue",
    "            followers_by_document.setdefault(chunk.doc_id, []).append(index)",
)

HYBRID_NEW = lines(
    '        followers_by_document: dict[str, list[int]] = {}',
    "        for index, chunk in enumerate(self.index.chunks):",
    "            if _the_first_chunk(chunk):",
    "                continue",
    "            followers_by_document.setdefault(chunk.doc_id, []).append(index)",
)

HYBRID_LEAD_OLD = lines(
    "            chunk = hit.chunk",
    '            if str(getattr(chunk, "ordinal", "") or "") != "0":',
    "                continue",
)

HYBRID_LEAD_NEW = lines(
    "            chunk = hit.chunk",
    "            if not _the_first_chunk(chunk):",
    "                continue",
)

HYBRID_ANCHOR_OLD = lines(
    "HEADING_COVERAGE = 0.66",
)

HYBRID_ANCHOR_NEW = lines(
    "HEADING_COVERAGE = 0.66",
    "",
    "",
    HELPER,
)

ANSWERER_OLD = lines(
    '        if str(getattr(hit.chunk, "ordinal", "") or "") != "0":',
    "            return []",
)

ANSWERER_NEW = lines(
    "        if not _the_first_chunk(hit.chunk):",
    "            return []",
)

ANSWERER_IMPORT_OLD = lines(
    "from ..retrieval.hybrid import",
)

ANSWERER_IMPORT_NEW = lines(
    "from ..retrieval.hybrid import",
)


def splice(text: str, old: str, new: str, label: str) -> str:
    """Replace one block, or refuse the whole file."""

    if old not in text:
        raise SystemExit(f"the {label} is not in the file -- nothing was written")
    return text.replace(old, new, 1)


def main() -> int:
    if "def _the_first_chunk" not in HYBRID.read_text(encoding="utf-8"):
        source = HYBRID.read_text(encoding="utf-8", newline="")
        patched = splice(source, HYBRID_ANCHOR_OLD, HYBRID_ANCHOR_NEW, "the helper's place")
        patched = splice(patched, HYBRID_OLD, HYBRID_NEW, "the followers")
        patched = splice(patched, HYBRID_LEAD_OLD, HYBRID_LEAD_NEW, "the lead")
        HYBRID.write_text(patched, encoding="utf-8", newline="")
        print("patched", HYBRID)
    else:
        print("the retriever already knows a first chunk")

    if "_the_first_chunk" not in ANSWERER.read_text(encoding="utf-8"):
        source = ANSWERER.read_text(encoding="utf-8", newline="")
        patched = splice(source, ANSWERER_OLD, ANSWERER_NEW, "the answerer's check")
        patched = splice(
            patched,
            "from ..retrieval.hybrid import",
            "from ..retrieval.hybrid import _the_first_chunk",
            "the import of the helper",
        )
        ANSWERER.write_text(patched, encoding="utf-8", newline="")
        print("patched", ANSWERER)
    else:
        print("the answerer already knows a first chunk")
    return 0


if __name__ == "__main__":
    sys.exit(main())
