"""A Bangla question is matched by the English words it stands for.

The replay of a Bangla answer in English came back refused, and the
reason was here: **the asked words of a Bangla question were empty**.

`_asked_words` reads the Latin words of the question, and a Bangla
question has none -- so every comparison came out at zero, the passage
that held the answer looked like a passage that held nothing, and the
picker had no words to work with either.

The glossary already says what a Bangla question stands for --
"পরীক্ষা" is "exam, examination" -- and the answerer already keeps
those groups.  So the asked words are the question's own words **and**
the English words it stands for.
"""

from __future__ import annotations

import pathlib

ROOT = pathlib.Path(r"C:\Users\Rasel-HR\.minimax-agent\projects\campus-pu")
ANSWERER = ROOT / "campus_pu" / "grounding" / "answerer.py"

EDITS: list[tuple[str, str]] = [
    (
        '''    def _asked_words(self, question: str) -> set[str]:
        """The words of a question that carry its **subject**."""

        words: set[str] = set()
        for word in re.findall(r"[a-z0-9']+", (question or "").lower()):
            word = word.replace("'", "")
            if len(word) <= 2:
                continue
            if word in self.QUESTION_WORDS:
                continue
            stem = word[:-1] if word.endswith("s") else word
            if stem in self.QUESTION_WORDS:
                continue
            words.add(word)
        return words
''',
        '''    def _asked_words(
        self,
        question: str,
        groups: dict[str, list[str]] | None = None,
    ) -> set[str]:
        """The words of a question that carry its **subject**.

        A Bangla question has no Latin words in it and the passages
        are in English, so the English words the question stands for
        are asked for as well: "আমার পরবর্তী পরীক্ষা কবে?" is about
        "exam" and "examination", and without them every comparison
        came out at zero -- the passage that held the answer looked
        like a passage that held nothing.
        """

        words: set[str] = set()
        for word in re.findall(r"[a-z0-9']+", (question or "").lower()):
            word = word.replace("'", "")
            if len(word) <= 2:
                continue
            if word in self.QUESTION_WORDS:
                continue
            stem = word[:-1] if word.endswith("s") else word
            if stem in self.QUESTION_WORDS:
                continue
            words.add(word)
        for english in (groups or {}).values():
            for raw in english:
                word = str(raw or "").strip().lower()
                if len(word) <= 2 or word in self.QUESTION_WORDS:
                    continue
                stem = word[:-1] if word.endswith("s") else word
                if stem in self.QUESTION_WORDS:
                    continue
                words.add(word)
        return words
''',
    ),
    # The three places that ask the question's words use the groups.
    (
        '''        asked = self._asked_words(question)
        blocks: list[str] = []
''',
        '''        asked = self._asked_words(question, getattr(prepared, "groups", None))
        blocks: list[str] = []
''',
    ),
    (
        '''            asked = self._asked_words(getattr(prepared, "question", "") or "")
            holding = self._closest_source(prepared, content)
''',
        '''            asked = self._asked_words(
                getattr(prepared, "question", "") or "",
                getattr(prepared, "groups", None),
            )
            holding = self._closest_source(prepared, content)
''',
    ),
    (
        '''        asked = self._asked_words(getattr(prepared, "question", "") or "")
        return Answer(
''',
        '''        asked = self._asked_words(
            getattr(prepared, "question", "") or "",
            getattr(prepared, "groups", None),
        )
        return Answer(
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
    return 0 if patch(ANSWERER, EDITS, "the English words the question stands for") else 1


if __name__ == "__main__":
    raise SystemExit(main())
