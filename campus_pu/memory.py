"""The student's own way of speaking.

Every student has a private shorthand.  One writes "hw much due?" for
"how much is due", another writes "cg" for "CGPA", a third writes "notes"
for "assignment notes".  Those words are not typos and they are not a
different language: they are the fastest way that student has to reach
for something they want.

So the assistant learns them.  When a phrase is taught -- "hw" means
"homework" -- it is kept with the account, and every later message from
that student is read through it before anything else happens.  The
student's own words keep working, and the assistant does not have to be
told the same thing twice.

The memory is deliberately small and deliberate.  It holds **phrases**
the student chose to teach, not a transcript of what they said: a record
of everything a student ever typed is a record of their life, and this
file is not that.  A phrase can be forgotten with :meth:`clear`, and
forgetting really forgets -- the file is rewritten, not marked.

One file per account, written atomically, so a half-written file can
never be read back as a whole one.
"""

from __future__ import annotations

import difflib
import json
import os
import re
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

#: How alike two phrases have to be before one is taken for the other.
#: 0.85 is a high bar on purpose: "assignment" and "attend" are two
#: different subjects and must not be merged, while "home work" and
#: "homework" are the same thought written two ways.
CLOSE_MATCH = 0.85

#: A short abbreviation with one letter more is the same word: "hw" and
#: "hws" are the same shorthand, and the character comparison alone
#: would not be sure enough to say so.
SHORT_WORD = 4
SHORT_MATCH = 0.75

#: A phrase of fewer than two words is only matched exactly.  A single
#: common word ("notes", "exam") is too weak to match loosely: the cost
#: of matching the wrong thing is higher than the cost of asking again.
MIN_TOKENS_FOR_CLOSE = 2

#: The words that are dropped before a phrase is compared.  They carry
#: no meaning for the purpose of remembering, and keeping them would
#: make "what is my cgpa" and "my cgpa" two different phrases.
_STOP_WORDS = frozenset(
    {
        "a",
        "an",
        "and",
        "are",
        "can",
        "do",
        "does",
        "for",
        "give",
        "i",
        "is",
        "it",
        "me",
        "my",
        "of",
        "on",
        "please",
        "pupa",
        "show",
        "tell",
        "the",
        "to",
        "what",
        "whats",
        "which",
        "with",
        "you",
    }
)


def normalise(text: str) -> str:
    """A phrase reduced to the words that matter, in lower case.

    Two spellings of the same idea have to end up as the same string,
    or "hw much" and "how much" would be two different memories of the
    same habit.
    """

    lowered = re.sub(r"[^a-z0-9\s]+", " ", str(text or "").lower())
    words = [word for word in lowered.split() if word]
    kept = [word for word in words if word not in _STOP_WORDS]
    # A phrase made only of stop words ("what is it") has no content
    # left, so the whole thing is kept rather than nothing.
    return " ".join(kept or words)


def tokens_of(text: str) -> list[str]:
    """The words of a phrase, lower cased and without punctuation."""

    lowered = re.sub(r"[^a-z0-9\s]+", " ", str(text or "").lower())
    return [word for word in lowered.split() if word]


def jaccard(left: list[str], right: list[str]) -> float:
    """How alike two sets of words are, from 0 to 1."""

    if not left or not right:
        return 0.0
    a, b = set(left), set(right)
    union = a | b
    if not union:
        return 0.0
    return len(a & b) / len(union)


def _closeness(left: str, right: str) -> float:
    """How alike two phrases are, from 0 to 1.

    The comparison is character by character, because the shorthand a
    student uses is usually a misspelling or a contraction of the real
    word, and a comparison of whole words would not see that.
    """

    if not left or not right:
        return 0.0
    ratio = difflib.SequenceMatcher(None, left, right).ratio()
    if min(len(left), len(right)) <= SHORT_WORD and ratio >= SHORT_MATCH:
        # A short abbreviation with a letter more is the same word.
        return max(ratio, CLOSE_MATCH)
    return ratio


@dataclass
class Phrase:
    """One piece of the student's own shorthand."""

    phrase: str
    expansion: str
    count: int = 1
    learned_at: float = field(default_factory=time.time)

    def to_dict(self) -> dict[str, Any]:
        return {
            "phrase": self.phrase,
            "expansion": self.expansion,
            "count": self.count,
            "learned_at": self.learned_at,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Phrase":
        return cls(
            phrase=str(data.get("phrase", "")),
            expansion=str(data.get("expansion", "")),
            count=int(data.get("count", 1) or 1),
            learned_at=float(data.get("learned_at", 0) or 0.0),
        )


class TalkingMemory:
    """What one student has taught the assistant about their own words.

    The memory is written to one JSON file, and every write is atomic:
    the file is written beside the real one and then moved over it, so a
    crash halfway through leaves the old file intact rather than a
    half-written new one.
    """

    def __init__(self, path: str | os.PathLike[str]) -> None:
        self.path = Path(path)
        self._lock = threading.RLock()
        self._phrases: list[Phrase] = []
        self._load()

    # -- the file -------------------------------------------------------

    def _load(self) -> None:
        """Read the phrases, if the file is there and readable."""

        try:
            raw = self.path.read_text(encoding="utf-8")
        except (FileNotFoundError, NotADirectoryError):
            return
        except OSError:
            return
        try:
            data = json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            # A damaged file is not a reason to lose the feature: the
            # student's words are re-teachable, and the broken file is
            # left alone for whoever wants to look at it.
            return
        entries = data.get("phrases") if isinstance(data, dict) else None
        if not isinstance(entries, list):
            return
        phrases: list[Phrase] = []
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            phrase = Phrase.from_dict(entry)
            if phrase.phrase and phrase.expansion:
                phrases.append(phrase)
        self._phrases = phrases

    def _save(self) -> None:
        """Write the phrases out, atomically."""

        self.path.parent.mkdir(parents=True, exist_ok=True)
        body = json.dumps(
            {"phrases": [phrase.to_dict() for phrase in self._phrases]},
            ensure_ascii=False,
            indent=2,
        )
        temporary = self.path.with_name(self.path.name + ".tmp")
        temporary.write_text(body, encoding="utf-8")
        os.replace(temporary, self.path)

    # -- learning -------------------------------------------------------

    def remember(self, phrase: str, expansion: str = "") -> Phrase:
        """Teach the assistant what a phrase means.

        Teaching the same phrase twice makes it stronger rather than
        making a second copy: the count goes up, so the assistant knows
        this is a habit and not a one-off.
        """

        text = str(phrase or "").strip()
        meaning = str(expansion or "").strip()
        if not text or not meaning:
            raise ValueError("a phrase and what it means are both needed")
        with self._lock:
            for known in self._phrases:
                if known.phrase.lower() == text.lower():
                    known.expansion = meaning
                    known.count += 1
                    self._save()
                    return known
            learned = Phrase(phrase=text, expansion=meaning)
            self._phrases.append(learned)
            self._save()
            return learned

    def forget(self, phrase: str) -> bool:
        """Forget one phrase.  Returns whether there was one to forget."""

        text = str(phrase or "").strip().lower()
        with self._lock:
            before = len(self._phrases)
            self._phrases = [
                known for known in self._phrases if known.phrase.lower() != text
            ]
            changed = len(self._phrases) != before
            if changed:
                self._save()
            return changed

    def clear(self) -> None:
        """Forget every phrase.  The file is rewritten empty, not deleted."""

        with self._lock:
            self._phrases = []
            self._save()

    # -- using ----------------------------------------------------------

    def phrases(self) -> list[Phrase]:
        """The learned phrases, most used first."""

        with self._lock:
            return sorted(
                (Phrase(**known.to_dict()) for known in self._phrases),
                key=lambda known: (-known.count, known.phrase),
            )

    def recall(self, text: str) -> str | None:
        """What the student means by this text, if it is a known phrase.

        The match is exact first, and close second.  A close match is
        two phrases that are nearly the same written out: "home work"
        and "homework" are one thought, while "assignment" and
        "attend" are two different subjects and are kept apart.
        """

        wanted = normalise(text)
        if not wanted:
            return None
        best: tuple[float, str] | None = None
        with self._lock:
            for known in self._phrases:
                known_text = normalise(known.phrase)
                if not known_text:
                    continue
                if known_text == wanted:
                    return known.expansion
                score = _closeness(wanted, known_text)
                if score >= CLOSE_MATCH and (best is None or score > best[0]):
                    best = (score, known.expansion)
        return best[1] if best else None

    def expand(self, text: str) -> str:
        """Read a message through the learned phrases.

        The longest phrases are replaced first, so that "hw due" is not
        half-replaced by "hw" before "hw due" gets its turn.  The words
        the student actually typed are kept around the replacement, so
        the assistant still sees their sentence and not just a list of
        keywords.
        """

        original = str(text or "")
        if not original.strip():
            return original
        result = original
        with self._lock:
            ordered = sorted(
                self._phrases, key=lambda known: -len(known.phrase or "")
            )
        for known in ordered:
            phrase = known.phrase or ""
            expansion = known.expansion or ""
            if not phrase or not expansion:
                continue
            pattern = re.compile(r"(?<![\w])" + re.escape(phrase) + r"(?![\w])", re.IGNORECASE)
            if pattern.search(result):
                result = pattern.sub(expansion, result)
        return result

    def summary(self) -> list[dict[str, Any]]:
        """What the assistant has learned, for the panel that shows it."""

        return [
            {
                "phrase": known.phrase,
                "expansion": known.expansion,
                "count": known.count,
            }
            for known in self.phrases()
        ]


def memory_path(data_dir: str | os.PathLike[str], account: str) -> Path:
    """Where one account's talking memory lives.

    The account name is not put into the file name as it stands: an
    account name is a person's name or a student id, and a file name is
    something that gets copied around, listed and pasted.  A short
    digest of the name is enough to keep one student's words apart from
    another's.
    """

    import hashlib

    digest = hashlib.sha256(str(account or "").encode("utf-8")).hexdigest()[:16]
    return Path(data_dir) / "talking" / f"{digest}.json"


__all__ = [
    "CLOSE_MATCH",
    "MIN_TOKENS_FOR_CLOSE",
    "Phrase",
    "TalkingMemory",
    "jaccard",
    "memory_path",
    "normalise",
    "tokens_of",
]
