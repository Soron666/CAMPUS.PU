"""A label is not a passage: the content comes in beside it.

The student's own WhatsApp document holds a message like this:

    **.** in *CSE401-19 (Software Engineering)*: @all CSE401/19
    Final Exam Suggestion

    # Software Architecture & Testing
    • What is Layered Architecture Pattern?
    ...

The label was one chunk and the list under it another, so "mid exam
suggestions" found the label -- it holds the very words of the question
-- and quoted it.  The student was shown the name of the thing and none
of the thing.

Two changes, in the two places that can put them right:

* **The retriever** puts the chunks that follow a lead in **beside**
  it, the same way the rows of a schedule go in beside its heading.
  A lead is a label when it is short: a chunk that carries a body of
  its own is not a label, and nothing is added for it.
* **The answerer** quotes that content with the label, each chunk with
  its own label, so the citation points at the text the student is
  shown.

The chunker is not touched: a chunk stays filed under the section its
own text came from.

Usage:
    python diagnostics/_patch_a_label_is_not_a_passage.py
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


# -- the retriever ------------------------------------------------------

RETRIEVER_OLD = lines(
    "        # The row goes **next to** its heading, not at the end of the",
    "        # list.  The answering layer reads the first passages of the",
    "        # list, and a row at the end of it is a row that is never read.",
    "        out: list[SearchHit] = []",
    "        for hit in hits:",
    "            out.append(hit)",
    "            row = by_heading.get(hit.chunk.chunk_id)",
    "            if row is not None:",
    "                out.append(row)",
    "        return out",
)

RETRIEVER_NEW = lines(
    "        # The row goes **next to** its heading, not at the end of the",
    "        # list.  The answering layer reads the first passages of the",
    "        # list, and a row at the end of it is a row that is never read.",
    "        out: list[SearchHit] = []",
    "        for hit in hits:",
    "            out.append(hit)",
    "            row = by_heading.get(hit.chunk.chunk_id)",
    "            if row is not None:",
    "                out.append(row)",
    "        # A **label** is not a passage either.  The first chunk of a",
    "        # document is sometimes the label of what follows: \"Final Exam",
    "        # Suggestion\" and the group it came from.  The label holds the",
    "        # words of the question, so it is found, and the list it names",
    "        # is in the chunks that follow -- and those come in beside it.",
    "        out = self._the_content_beside_a_label(out, seen, scored, lexical_norm, dense_scores)",
    "        return out",
    "",
    "    def _the_content_beside_a_label(",
    "        self,",
    "        hits: list[SearchHit],",
    "        seen: set[str],",
    "        scored: list[tuple[float, int]],",
    "        lexical_norm: np.ndarray,",
    "        dense_scores: np.ndarray,",
    "    ) -> list[SearchHit]:",
    '        """Put the content of a document in beside the label that names it.',
    "",
    "        A lead chunk is a **label** when it is short: it names the thing",
    "        and holds none of it.  The content is in the chunks that follow,",
    "        and the answerer quotes them with the label.",
    "",
    "        Only a few followers are added, and only for a small document, so",
    "        that the cut grows by a little and not by a flood.",
    '        """',
    "",
    "        if not hits:",
    "            return hits",
    "        followers_by_document: dict[str, list[int]] = {}",
    "        for index, chunk in enumerate(self.index.chunks):",
    '            if str(getattr(chunk, "ordinal", "") or "") == "0":',
    "                continue",
    "            followers_by_document.setdefault(chunk.doc_id, []).append(index)",
    "        if not followers_by_document:",
    "            return hits",
    "",
    "        fused_by_index = dict(scored)",
    "        added: dict[str, list[SearchHit]] = {}",
    "        for hit in hits:",
    "            chunk = hit.chunk",
    '            if str(getattr(chunk, "ordinal", "") or "") != "0":',
    "                continue",
    "            # A lead that carries a body of its own is not a label.",
    "            if len(chunk.text or \"\") >= _LABEL_CHARS:",
    "                continue",
    "            candidates = [",
    "                index",
    "                for index in followers_by_document.get(chunk.doc_id, [])",
    "                if self.index.chunks[index].chunk_id not in seen",
    "            ][:4]",
    "            if not candidates:",
    "                continue",
    "            rows: list[SearchHit] = []",
    "            for index in candidates:",
    "                seen.add(self.index.chunks[index].chunk_id)",
    "                rows.append(",
    "                    SearchHit(",
    "                        chunk=self.index.chunks[index],",
    "                        score=float(fused_by_index.get(index, 0.0)),",
    "                        lexical_score=float(lexical_norm[index]),",
    "                        dense_score=float(dense_scores[index]),",
    "                        rank=hit.rank,",
    "                    )",
    "                )",
    "            added[chunk.chunk_id] = rows",
    "        if not added:",
    "            return hits",
    "        out: list[SearchHit] = []",
    "        for hit in hits:",
    "            out.append(hit)",
    "            out.extend(added.get(hit.chunk.chunk_id, []))",
    "        return out",
)

LABEL_CONST_OLD = lines(
    "HEADING_COVERAGE = 0.66",
)

LABEL_CONST_NEW = lines(
    "HEADING_COVERAGE = 0.66",
    "",
    "",
    "#: How long a lead chunk may be and still be a **label** rather than a",
    "#: body.  A chunk that says \"Final Exam Suggestion\" names the thing and",
    "#: holds none of it; the list under it is in the chunks that follow.",
    "_LABEL_CHARS = 300",
)

# -- the answerer -------------------------------------------------------

ANSWERER_OLD = lines(
    "        hit, position, matched, own = found",
    '        label = f"S{position + 1}"',
    '        title = hit.chunk.title or "your document"',
    '        quoted = "\\n\\n".join(f"{block} [{label}]" for block in matched[:4])',
)

ANSWERER_NEW = lines(
    "        hit, position, matched, own = found",
    '        label = f"S{position + 1}"',
    '        title = hit.chunk.title or "your document"',
    "        blocks = [(block, label) for block in matched[:4]]",
    "        # A label is not a passage.  \"Final Exam Suggestion\" names the",
    "        # thing and holds none of it, and the list under it is the thing.",
    "        # The retriever puts that content in beside the label, so it is",
    "        # the passage that follows -- and each chunk is quoted with its",
    "        # own label, so the citation points at the text the student is",
    "        # shown.",
    "        for block, follower_label in self._the_content_after(prepared, hit, position):",
    "            if len(blocks) >= 10:",
    "                break",
    "            blocks.append((block, follower_label))",
    '        quoted = "\\n\\n".join(f"{block} [{block_label}]" for block, block_label in blocks)',
)

ANSWERER_HELPER_OLD = lines(
    "    def _names_their_own_section(self, blocks: list[str], register: list[Any]) -> bool:",
)

ANSWERER_HELPER_NEW = lines(
    "    def _the_content_after(",
    "        self, prepared: PreparedAnswer, hit: SearchHit, position: int",
    "    ) -> list[tuple[str, str]]:",
    '        """The chunks of the same document that follow the one that was quoted.',
    "",
    "        A lead chunk that is a **label** names the thing and holds none of",
    "        it.  The retriever puts the chunks that follow it in beside it, so",
    "        they are the passages after it in the list, and each one is quoted",
    "        with its own label.",
    '        """',
    "",
    '        if str(getattr(hit.chunk, "ordinal", "") or "") != "0":',
    "            return []",
    "        out: list[tuple[str, str]] = []",
    "        offset = 1",
    "        for follower in list(prepared.hits)[position + 1:]:",
    "            if follower.chunk.doc_id != hit.chunk.doc_id:",
    "                break",
    "            label = f\"S{position + 1 + offset}\"",
    "            for block in (follower.chunk.text or \"\").split(\"\\n\\n\"):",
    "                if block.strip():",
    "                    out.append((block.strip(), label))",
    "            offset += 1",
    "            if len(out) >= 6:",
    "                break",
    "        return out",
    "",
    "    def _names_their_own_section(self, blocks: list[str], register: list[Any]) -> bool:",
)


def splice(text: str, old: str, new: str, label: str) -> str:
    """Replace one block, or refuse the whole file."""

    if old not in text:
        raise SystemExit(f"the {label} is not in the file -- nothing was written")
    return text.replace(old, new, 1)


def main() -> int:
    if "_the_content_beside_a_label" not in HYBRID.read_text(encoding="utf-8"):
        source = HYBRID.read_text(encoding="utf-8", newline="")
        patched = splice(source, RETRIEVER_OLD, RETRIEVER_NEW, "the retriever's rows")
        patched = splice(patched, LABEL_CONST_OLD, LABEL_CONST_NEW, "the label's length")
        HYBRID.write_text(patched, encoding="utf-8", newline="")
        print("patched", HYBRID)
    else:
        print("the retriever already puts the content beside a label")

    if "_the_content_after" not in ANSWERER.read_text(encoding="utf-8"):
        source = ANSWERER.read_text(encoding="utf-8", newline="")
        patched = splice(source, ANSWERER_OLD, ANSWERER_NEW, "the quoted blocks")
        patched = splice(
            patched, ANSWERER_HELPER_OLD, ANSWERER_HELPER_NEW, "the helper"
        )
        ANSWERER.write_text(patched, encoding="utf-8", newline="")
        print("patched", ANSWERER)
    else:
        print("the answerer already quotes the content beside a label")
    return 0


if __name__ == "__main__":
    sys.exit(main())
