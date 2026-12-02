"""The row goes next to its heading, not at the end of the list.

The rows were added to the cut, but at the end of it -- and the
answering layer reads the **first** passages of the list.  So the row
was there and was never read: the model was shown the heading of the
schedule and asked for a date, exactly as before.

A row belongs to its heading, and it goes where its heading is.

Run this once; it is atomic per file.
"""

from __future__ import annotations

import pathlib
import sys

TARGET = pathlib.Path(
    r"C:\Users\Rasel-HR\.minimax-agent\projects\campus-pu"
    r"\campus_pu\retrieval\hybrid.py"
)

OLD = '''        fused_by_index = dict(scored)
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
'''

NEW = '''        fused_by_index = dict(scored)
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
'''


def main() -> int:
    raw = TARGET.read_bytes().decode("utf-8")
    if "by_heading" in raw:
        print("already done")
        return 0
    crlf = "\r\n" in raw
    text = raw.replace("\r\n", "\n")
    if text.count(OLD) != 1:
        raise SystemExit("the file does not contain what was expected")
    text = text.replace(OLD, NEW, 1)
    if crlf:
        text = text.replace("\n", "\r\n")
    TARGET.write_bytes(text.encode("utf-8"))
    print("the row goes next to its heading now")
    return 0


if __name__ == "__main__":
    sys.exit(main())
