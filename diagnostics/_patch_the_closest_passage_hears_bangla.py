"""A Bangla question's passage is chosen by the words it stands for.

`_closest_source` reads the Latin words of the question to decide
which passage of the record is about it.  A Bangla question has no
Latin words, so every passage scored zero and the first one won --
and then the passage that was quoted shared no word with the
question, so nothing was quoted and the student was refused.

So the English words the question stands for are counted as well.
"""

from __future__ import annotations

import pathlib

ROOT = pathlib.Path(r"C:\Users\Rasel-HR\.minimax-agent\projects\campus-pu")
ANSWERER = ROOT / "campus_pu" / "grounding" / "answerer.py"

EDITS: list[tuple[str, str]] = [
    (
        '''        question = str(getattr(prepared, "question", "") or "")
        words = {word for word in re.findall(r"[a-z0-9']+", question.lower()) if len(word) > 2}
        best = None
''',
        '''        question = str(getattr(prepared, "question", "") or "")
        words = {word for word in re.findall(r"[a-z0-9']+", question.lower()) if len(word) > 2}
        # A Bangla question has no Latin words in it, so every passage
        # scored the same and the first one won -- and then it shared
        # no word with the question.  The English words the question
        # stands for are counted as well.
        for english in (getattr(prepared, "groups", None) or {}).values():
            for raw in english:
                word = str(raw or "").strip().lower()
                if len(word) > 2:
                    words.add(word)
        best = None
''',
    ),
]


def patch(path: pathlib.Path, edits: list[tuple[str, str]], marker: str) -> bool:
    """Apply the edits to one file, keeping the endings it already had."""

    raw = path.read_bytes()
    crlf = raw.count(b"\r\n") > raw.count(b"\n") / 2
    text = raw.decode("utf-8").replace("\r\n", "\n")
    if marker in text:
        print(f"{path.name}: already patched")
        return True
    for old, new in edits:
        if old not in text:
            print(f"{path.name}: NOT FOUND -- {old.splitlines()[0][:70]}")
            return False
        text = text.replace(old, new, 1)
    out = text.replace("\n", "\r\n") if crlf else text
    path.write_bytes(out.encode("utf-8"))
    print(f"{path.name}: patched ({len(edits)} edits)")
    return True


def main() -> int:
    return 0 if patch(ANSWERER, EDITS, "The English words the question") else 1


if __name__ == "__main__":
    raise SystemExit(main())
