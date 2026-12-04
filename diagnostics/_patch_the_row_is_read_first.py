"""The student's own row is read first.

The model was shown the record's passage before the row, and the record
says the transcript holds no grade for the course -- so the answer
opened with the absence of a grade and the mark came second.

The row is the most specific evidence there is, so it is the **first**
thing the model reads.  That is the rule the prompt already states
("for a personal question it is the most specific evidence there is"),
and here the most specific evidence is not in the record at all.

Usage:
    python diagnostics/_patch_the_row_is_read_first.py
"""

from __future__ import annotations

import pathlib
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = pathlib.Path(__file__).resolve().parents[1]


def splice(path: pathlib.Path, old: str, new: str, marker: str) -> None:
    """Put ``new`` in place of ``old``, keeping the file's own line endings."""

    raw = path.read_bytes()
    eol = b"\r\n" if b"\r\n" in raw else b"\n"
    old_bytes = old.replace("\n", eol.decode()).encode("utf-8")
    new_bytes = new.replace("\n", eol.decode()).encode("utf-8")
    if old_bytes not in raw:
        if new_bytes in raw:
            print(f"  already done: {path.name} ({marker})")
            return
        raise SystemExit(f"the text to replace is not in {path.name} ({marker})")
    path.write_bytes(raw.replace(old_bytes, new_bytes, 1))
    print(f"  patched: {path.name} ({marker})")


def main() -> int:
    answerer = ROOT / "campus_pu" / "grounding" / "answerer.py"

    splice(
        answerer,
        """        for position, (label, body, hit) in enumerate(corpus_bodies):
            note = figure_notes.get(position) or day_notes.get(position)
            if note:
                body = f"{body}\\n\\n{note}"
            labelled.append((label, body))
            source_map[label] = body
            source_payloads.append(_source_payload(hit, label))""",
        """        for position, (label, body, hit) in enumerate(corpus_bodies):
            note = figure_notes.get(position) or day_notes.get(position)
            if note:
                body = f"{body}\\n\\n{note}"
            if own_row_hit is not None and hit.chunk.chunk_id == own_row_hit.chunk.chunk_id:
                # The student's own row is the most specific evidence there
                # is, so it is the **first** thing the model reads.  The
                # record's own passage says the transcript holds no grade
                # for the course -- true, and the reason the row was
                # looked for -- and a model that reads that first opens
                # its answer with the absence of a grade and gives the
                # mark second.
                labelled.insert(0, (label, body))
            else:
                labelled.append((label, body))
            source_map[label] = body
            source_payloads.append(_source_payload(hit, label))""",
        "the row is read first",
    )

    print("done")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
