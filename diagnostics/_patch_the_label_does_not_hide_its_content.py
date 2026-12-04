"""The content of a label is in the list even when another label is beside it.

The answer for "CSE403 marks" quoted the file's **header** and nothing
else:

    Your document "CSE403.17 Marks Until Mid.pdf" says [S1]:
    This is the file **CSE403.17 Marks Until Mid.pdf** that arrived on
    the student's linked phone.  It was read (2 pages) and this is what
    it says.

The rows are in the list -- the student's own row says the mark -- but
the walk that looks for them stopped at the first hit from another
document.  Two marks sheets that are nearly the same file score the
same, so one document's label sits next to the other's, and the walk
stopped there.

The walk now **skips** the other documents and keeps looking for the
content of the document it was asked about.

The file is LF.
"""

from __future__ import annotations

import sys
from pathlib import Path

ANSWERER = (
    Path(__file__).resolve().parent.parent / "campus_pu" / "grounding" / "answerer.py"
)


def splice(text: str, old: str, new: str, what: str) -> str:
    """Replace one block of the file, once, and say if it was already there."""

    if new in text:
        print(f"  {what}: already done")
        return text
    if old not in text:
        raise SystemExit(f"  {what}: the block to replace was not found")
    print(f"  {what}: patched")
    return text.replace(old, new, 1)


def main() -> int:
    original = ANSWERER.read_text(encoding="utf-8")
    text = original

    text = splice(
        text,
        """        if not _the_first_chunk(hit.chunk):
            return []
        out: list[tuple[str, str]] = []
        offset = 1
        for follower in list(prepared.hits)[position + 1:]:
            if follower.chunk.doc_id != hit.chunk.doc_id:
                break
            label = f"S{position + 1 + offset}"
            for block in (follower.chunk.text or "").split("\\n\\n"):
                if block.strip():
                    out.append((block.strip(), label))
            offset += 1
            if len(out) >= 6:
                break
        return out""",
        """        if not _the_first_chunk(hit.chunk):
            return []
        out: list[tuple[str, str]] = []
        hits = list(prepared.hits)
        for index in range(position + 1, len(hits)):
            follower = hits[index]
            if follower.chunk.doc_id != hit.chunk.doc_id:
                # Another document's label can come between the label and
                # the content it names: two files that are nearly the
                # same score the same, so one label sits next to the
                # other's.  The content of the document that was quoted
                # is still in the list -- further down it -- so the walk
                # **skips** the other documents and keeps looking.
                continue
            label = f"S{index + 1}"
            for block in (follower.chunk.text or "").split("\\n\\n"):
                if block.strip():
                    out.append((block.strip(), label))
            if len(out) >= 6:
                break
        return out""",
        "the walk past another document's label",
    )

    if text == original:
        print("nothing to do")
        return 0

    if "\r\n" in text:
        print("  the file is written with LF line endings")
        text = text.replace("\r\n", "\n")

    ANSWERER.write_text(text, encoding="utf-8", newline="\n")
    print(f"answerer.py written: {ANSWERER}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
