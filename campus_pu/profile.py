"""What PUPA knows about the student herself.

There are two kinds of memory in CAMPUS.PU, and they are kept apart on
purpose:

* :mod:`campus_pu.memory` holds the student's **words** -- "hw" means
  "homework".  It is a dictionary, and it is read *before* the question is
  understood.
* this module holds the student **herself** -- her name, her semester, her
  department, the things she has told PUPA about how she studies.  It is
  read *after* the question is understood, to make the answer hers rather
  than the university's.

The difference matters because of the failure each one prevents.  A wrong
word changes what the question is about, and that is fatal.  A missing
fact about the student only makes an answer less personal, and the answer
is still the right answer.

So the facts are kept as **facts**, each with the name it is filed under:

    "remember my name is Rasel"          -> name    = Rasel
    "remember I am in semester 5"         -> semester = 5
    "remember my department is CSE"       -> department = CSE
    "remember I do not want group chat"   -> note    = I do not want group chat

A fact the student did not give is never written down, and a fact the
student gives twice is one fact with a higher count, not two facts.  Every
fact can be forgotten, and forgetting really forgets: the file is
rewritten, not marked.

One file per account, written atomically, so a half-written file can never
be read back as a whole one.
"""

from __future__ import annotations

import json
import os
import re
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

#: The facts with a name of their own.  These are the ones a student
#: means often enough to be worth a fixed file name: "my name is", "my
#: semester is", "my department is".  Anything else is filed under a name
#: taken from the sentence itself, which is what "remember that I am a
#: night owl" ends up as.
NAMED_FACTS: dict[str, tuple[str, ...]] = {
    "name": ("my name is", "i am called", "call me", "my name is"),
    "student id": ("my id is", "my student id is", "my roll is", "my roll number is"),
    "semester": ("i am in semester", "i am in sem", "my semester is", "i am a semester"),
    "department": ("my department is", "i study", "i am in department", "my subject is"),
    "batch": ("my batch is", "i am in batch", "my section is"),
    "phone": ("my phone is", "my number is", "my phone number is"),
}

#: The words that are dropped from the front of a fact's name.  "remember
#: that my hobby is painting" is filed under "hobby", not under "that my
#: hobby".
_NAME_NOISE = frozenset({"that", "the", "a", "an", "my", "i", "am", "is", "about"})

#: The names a fact may not have.  An empty name would make the fact
#: unfindable, and a name of one letter is not a name.
_MIN_NAME = 2
_MAX_NAME_WORDS = 4

#: The sentences that teach a fact.  They are narrow on purpose: a line
#: that merely mentions "is" is a question about the university, and must
#: not be swallowed.
_TEACH = (
    re.compile(
        r"^\s*(?:please\s+)?(?:remember|note|keep|store)\s+that\s+(.{1,120}?)\s*[.!?]?\s*$",
        re.IGNORECASE,
    ),
    re.compile(
        r"^\s*(?:please\s+)?(?:remember|note|keep)\s+(?:that\s+)?(.{1,120}?)\s*[.!?]?\s*$",
        re.IGNORECASE,
    ),
    re.compile(
        r"^\s*(?:from now on|for the record)\s*,?\s*(.{1,120}?)\s*[.!?]?\s*$",
        re.IGNORECASE,
    ),
)

#: "forget that ..." -- the way a fact is taken back.
_FORGET = re.compile(
    r"^\s*(?:please\s+)?(?:forget|unlearn|drop)\s+(?:that\s+)?(.{1,120}?)\s*[.!?]?\s*$",
    re.IGNORECASE,
)

#: A sentence about a **word** rather than about the student.  "hw means
#: homework" is a word, and the talking memory keeps it; the profile is
#: not where a word goes, and a word filed here would come back as
#: "I know that your hw is homework".
_WORD_LESSON = re.compile(
    r"^(.{1,60}?)\s+(?:means|refers to|stands for|is called)\s+(.{1,80})$",
    re.IGNORECASE,
)


def _clean(text: str) -> str:
    """A piece of text with the punctuation taken off the ends."""

    return str(text or "").strip().strip("\"'").strip()


def name_only(text: str) -> str:
    """The name of a thing, when the student names it and nothing else.

    "forget my semester" names the fact without giving its value, and
    the name is all that is needed to forget it.
    """

    body = _clean(text)
    words = [
        word
        for word in re.split(r"[^A-Za-z0-9]+", body.lower())
        if word and word not in _NAME_NOISE
    ]
    if not words:
        return ""
    return " ".join(words[:_MAX_NAME_WORDS])


def name_of_forgetting(text: str) -> str:
    """The name of the fact a student wants to forget.

    "forget that my name is Rasel" names the fact *with* its value, and
    "forget my semester" names it without.  Both are read the same way,
    and a line that names neither is not a fact to forget -- "forget hw"
    is a word to forget, and that is the talking memory's.
    """

    body = _clean(text)
    named = name_of(body)
    if named:
        return named
    raw = [word for word in re.split(r"[^A-Za-z0-9]+", body.lower()) if word]
    if len(raw) >= 2 and raw[0] in ("my", "the", "a", "an"):
        words = [word for word in raw[1:] if word not in _NAME_NOISE]
        if words:
            return " ".join(words[:_MAX_NAME_WORDS])
    return ""


def fact_from(text: str) -> tuple[str, str] | None:
    """The fact a line names, with or without a lesson around it.

    "remember my name is Rasel" and "my name is Rasel" are the same
    fact, and a student who types the second one has still said it.
    The name and the value come back, ready to be filed.
    """

    body = _clean(text)
    if not body:
        return None
    taught = taught_fact(body)
    source = taught if taught else body
    key = name_of(source)
    value = value_of(source)
    if not key or not value or len(key) < _MIN_NAME:
        return None
    return key, value


@dataclass
class Fact:
    """One thing the student has told PUPA about herself."""

    key: str
    value: str
    at: float = field(default_factory=time.time)
    count: int = 1

    def to_dict(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "value": self.value,
            "at": self.at,
            "count": self.count,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Fact":
        return cls(
            key=str(data.get("key", "")),
            value=str(data.get("value", "")),
            at=float(data.get("at", 0) or 0.0),
            count=int(data.get("count", 1) or 1),
        )


def name_of(text: str) -> str:
    """The name a fact is filed under.

    A named fact has a name of its own -- "name", "semester".  Anything
    else takes its name from the words before the "is", with the noise
    words taken out, so that "remember that my hobby is painting" is
    filed under "hobby".
    """

    body = _clean(text)
    lowered = body.lower()
    for key, leads in NAMED_FACTS.items():
        for lead in leads:
            if lowered.startswith(lead):
                return key
    # "X is Y" -- the name is what came before the "is".
    match = re.match(r"^(.{1,60}?)\s+(?:is|are|=|:)\s+(.{1,120})$", body, re.IGNORECASE)
    if not match:
        return ""
    words = [
        word
        for word in re.split(r"[^A-Za-z0-9]+", match.group(1).lower())
        if word and word not in _NAME_NOISE
    ]
    if not words:
        return ""
    return " ".join(words[:_MAX_NAME_WORDS])


def value_of(text: str) -> str:
    """The value of a fact -- what comes after the "is"."""

    body = _clean(text)
    match = re.match(r"^(?:.{1,60}?)\s+(?:is|are|=|:)\s+(.{1,120})$", body, re.IGNORECASE)
    if match:
        return _clean(match.group(1))
    # A sentence with no "is" in it is a note about the student rather
    # than a fact with a name, and the whole sentence is the value.
    return body


class Profile:
    """What one student has told PUPA about herself.

    The file is written atomically: it is written beside the real one and
    then moved over it, so a crash halfway through leaves the old file
    intact rather than a half-written new one.
    """

    def __init__(self, path: str | os.PathLike[str]) -> None:
        self.path = Path(path)
        self._lock = threading.RLock()
        self._facts: list[Fact] = []
        self._load()

    # -- the file -------------------------------------------------------

    def _load(self) -> None:
        """Read the facts, if the file is there and readable."""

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
            # facts are re-teachable, and the broken file is left alone
            # for whoever wants to look at it.
            return
        entries = data.get("facts") if isinstance(data, dict) else None
        if not isinstance(entries, list):
            return
        facts: list[Fact] = []
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            fact = Fact.from_dict(entry)
            if fact.key and fact.value:
                facts.append(fact)
        self._facts = facts

    def _save(self) -> None:
        """Write the facts out, atomically."""

        self.path.parent.mkdir(parents=True, exist_ok=True)
        body = json.dumps(
            {"facts": [fact.to_dict() for fact in self._facts]},
            ensure_ascii=False,
            indent=2,
        )
        temporary = self.path.with_name(self.path.name + ".tmp")
        temporary.write_text(body, encoding="utf-8")
        os.replace(temporary, self.path)

    # -- learning -------------------------------------------------------

    def remember(self, key: str, value: str) -> Fact:
        """File one fact under a name."""

        name = _clean(key).lower()
        text = _clean(value)
        if not name or not text:
            raise ValueError("a fact needs a name and a value")
        with self._lock:
            for known in self._facts:
                if known.key == name:
                    known.value = text
                    known.count += 1
                    known.at = time.time()
                    self._save()
                    return known
            learned = Fact(key=name, value=text)
            self._facts.append(learned)
            self._save()
            return learned

    def remember_sentence(self, text: str) -> Fact | None:
        """Read a sentence of the student's own words as a fact.

        Returns ``None`` when the sentence is not a fact -- when there is
        no name to be found in it, or no value to go with the name.  A
        sentence that cannot be filed is not filed badly; it is not filed.
        """

        body = _clean(text)
        if not body:
            return None
        key = name_of(body)
        value = value_of(body)
        if not key or not value:
            return None
        if len(key) < _MIN_NAME:
            return None
        return self.remember(key, value)

    def forget(self, key: str) -> bool:
        """Forget one fact.  Returns whether there was one to forget."""

        name = _clean(key).lower()
        with self._lock:
            before = len(self._facts)
            self._facts = [known for known in self._facts if known.key != name]
            changed = len(self._facts) != before
            if changed:
                self._save()
            return changed

    def clear(self) -> None:
        """Forget every fact.  The file is rewritten empty, not deleted."""

        with self._lock:
            self._facts = []
            self._save()

    # -- using ----------------------------------------------------------

    def facts(self) -> list[Fact]:
        """The facts, most recently learned first."""

        with self._lock:
            return sorted(
                (Fact(**known.to_dict()) for known in self._facts),
                key=lambda known: (-known.at, known.key),
            )

    def recall(self, key: str) -> str | None:
        """What the student said about one thing."""

        name = _clean(key).lower()
        with self._lock:
            for known in self._facts:
                if known.key == name:
                    return known.value
        return None

    def summary(self) -> list[dict[str, Any]]:
        """The facts, for the panel that shows them."""

        return [
            {"key": known.key, "value": known.value, "at": known.at, "count": known.count}
            for known in self.facts()
        ]

    def describe(self) -> str:
        """What PUPA knows about the student, in one sentence.

        An empty profile says so plainly.  It does not pretend to know
        the student when it has not been told anything.
        """

        facts = self.facts()
        if not facts:
            return ""
        parts = []
        for known in facts:
            parts.append(f"your {known.key} is {known.value}")
        if len(parts) == 1:
            body = parts[0]
        elif len(parts) == 2:
            body = f"{parts[0]} and {parts[1]}"
        else:
            body = ", ".join(parts[:-1]) + f" and {parts[-1]}"
        return f"I know that {body}."


def profile_path(data_dir: str | os.PathLike[str], account: str) -> Path:
    """Where one account's profile lives.

    The account name is not put into the file name as it stands: an
    account name is a person's name or a student id, and a file name is
    something that gets copied around, listed and pasted.  A short digest
    of the name is enough to keep one student's profile apart from
    another's.
    """

    import hashlib

    digest = hashlib.sha256(str(account or "").encode("utf-8")).hexdigest()[:16]
    return Path(data_dir) / "profile" / f"{digest}.json"


def taught_fact(text: str) -> str | None:
    """The fact a line of the student's words is teaching, if it is one.

    The line is returned whole, because the name and the value are both
    read out of it.  A line that is not a fact gives ``None``.
    """

    body = str(text or "").strip()
    if not body:
        return None
    if _FORGET.match(body):
        return None
    for pattern in _TEACH:
        match = pattern.match(body)
        if not match:
            continue
        inside = _clean(match.group(1))
        if not inside:
            continue
        if _WORD_LESSON.match(inside):
            # A word, not a fact.  The talking memory keeps it.
            return None
        # A fact has to have both a name and a value.  "remember that" on
        # its own is not a fact, and neither is a line with no "is" in it
        # that reads like a question.
        if name_of(inside) and value_of(inside):
            return inside
    return None


def forgotten_fact(text: str) -> str:
    """The fact a line of the student's words is taking back.

    A word is not a fact: "forget that hw means homework" is the talking
    memory's, and it must not be filed here as a fact called "hw means
    homework".
    """

    match = _FORGET.match(str(text or "").strip())
    if not match:
        return ""
    inside = _clean(match.group(1))
    if _WORD_LESSON.match(inside):
        return ""
    return inside


__all__ = [
    "Fact",
    "NAMED_FACTS",
    "Profile",
    "forgotten_fact",
    "name_of",
    "name_of_forgetting",
    "name_only",
    "profile_path",
    "taught_fact",
    "value_of",
]
