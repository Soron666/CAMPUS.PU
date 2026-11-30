"""What the student probably meant.

A student types "pupa, hw much is due" and the command layer does not
recognise it.  Two things can be true at once: the line is not a
command, and the student was trying to reach a command.  Treating the
second case as the first is the moment a student stops trusting the
tool -- they asked for something real, got a blank, and had no idea that
a different wording would have worked.

So this module finds the closest command and says so.  It is a small
piece of matching, not a language model: a suggestion has to be
*explainable* ("this is what you typed, this is what I would read it
as"), and it has to be wrong-able -- when nothing is close enough, the
honest answer is that PUPA did not understand, not a confident guess at
the nearest of eight commands.

The scoring is deliberately plain:

* an exact phrase is a perfect match;
* otherwise the two are compared word by word, and by how much of the
  sentence survives character-level editing;
* a word that the student misspelled is repaired first, because "cgpa"
  and "cgp" are the same request and a character-level comparison of
  them alone would be too weak to notice.
"""

from __future__ import annotations

import difflib
import re
from dataclasses import dataclass
from typing import Any

from .commands import COMMANDS

#: Below this the closest command is not really a match, and saying
#: "did you mean" would be a guess dressed up as a suggestion.  The
#: student is told plainly that the line was not understood instead.
FLOOR = 0.5

#: The words that carry no meaning for this purpose.  "what did they
#: say in the group" and "what is the weather in dhaka today" share
#: "what" and "in", and those two words are the whole of what they
#: have in common -- so they are not counted, or every question on
#: earth would look like a request for a command.
_FILLER = frozenset(
    {
        "a",
        "an",
        "and",
        "are",
        "can",
        "did",
        "do",
        "does",
        "for",
        "give",
        "i",
        "in",
        "is",
        "it",
        "me",
        "my",
        "of",
        "on",
        "please",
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

#: The words that make a line look like an attempt at a command even
#: when it is not one of them.  "show me my grade" is a command that
#: went wrong; "what is the weather" is a question that went elsewhere.
_COMMAND_SHAPES = (
    "show",
    "list",
    "give",
    "tell",
    "check",
    "open",
    "find",
    "get",
    "display",
    "see",
    "view",
    "my",
    "what",
    "which",
    "how",
    "when",
)

#: Words that mean the student was not reaching for a tool at all.
#: A line with one of these is left to the ordinary answer path.
_NOT_A_COMMAND = (
    "weather",
    "news",
    "define",
    "translate",
    "who is",
    "why is",
    "how do i write",
    "recipe",
    "joke",
)


@dataclass
class Suggestion:
    """One command the student may have meant."""

    name: str
    title: str
    button: str
    #: The phrase the student would type to get this command.
    phrase: str
    #: How close it is, from 0 to 1.
    score: float
    #: Why this one was picked, in words the student can read.
    reason: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "title": self.title,
            "button": self.button,
            "phrase": self.phrase,
            "score": round(self.score, 3),
            "reason": self.reason,
        }


def _words(text: str) -> list[str]:
    """The words of a line, lower cased and without punctuation."""

    lowered = re.sub(r"[^a-z0-9\s]+", " ", str(text or "").lower())
    return [word for word in lowered.split() if word]


def _meaningful(words: list[str]) -> list[str]:
    """The words of a line that carry the meaning."""

    return [word for word in words if word not in _FILLER]


def _overlap(left: list[str], right: list[str]) -> float:
    """How much of the request is in the phrase, from 0 to 1.

    This is measured against the *request*, not against the phrase: a
    short phrase that catches the whole meaning of a long request is a
    better match than a long phrase that shares a word or two.
    """

    left = _meaningful(left)
    right = _meaningful(right)
    if not left or not right:
        return 0.0
    left_set, right_set = set(left), set(right)
    shared = left_set & right_set
    if not shared:
        return 0.0
    return len(shared) / len(left_set)


def _ratio(left: str, right: str) -> float:
    """How alike two strings are, character by character."""

    if not left or not right:
        return 0.0
    return difflib.SequenceMatcher(None, left, right).ratio()


def _score(request: str, phrase: str) -> tuple[float, str]:
    """How well a phrase answers a request, and why.

    The words that carry no meaning are dropped first, because "what"
    and "in" are in half the sentences a student types and they mean
    nothing.  Then each word of the request is compared with each word
    of the phrase: a word that is nearly the same as another one is a
    misspelling of it, and "cgp" is a request for "cgpa".
    """

    request_words = _meaningful(_words(request))
    phrase_words = _meaningful(_words(phrase))
    if not request_words or not phrase_words:
        return 0.0, ""

    request_set = set(request_words)
    matched = request_set & set(phrase_words)
    misspelled = False
    for word in request_words:
        if word in matched:
            continue
        close = difflib.get_close_matches(word, phrase_words, n=1, cutoff=0.8)
        if close:
            matched.add(close[0])
            misspelled = True

    coverage = len(matched) / len(request_set)
    ratio = _ratio(" ".join(request_words), " ".join(phrase_words))
    # The words of the request matter most; the character-level closeness
    # only breaks a tie between two commands that share the same words.
    score = coverage * 0.75 + ratio * 0.25

    if request_set == set(phrase_words):
        return 1.0, "exactly what you typed"
    if coverage >= 0.99:
        return max(score, 0.9), (
            "the same words, with a misspelling fixed"
            if misspelled
            else "the same words, in another order"
        )
    if coverage >= 0.6:
        return score, "the same words, nearly"
    if ratio >= 0.8:
        return score, "very close to what you typed"
    if matched:
        return score, "some of the same words"
    return score, ""


def looks_like_a_command(text: str) -> bool:
    """Is this line trying to be a command at all?

    A line that is clearly a question about something else is left
    alone: suggesting "Classrooms" for "what is the weather" would be
    noise, and noise is what makes students stop reading the panel.
    """

    lowered = str(text or "").strip().lower()
    if not lowered:
        return False
    if any(marker in lowered for marker in _NOT_A_COMMAND):
        return False
    words = _words(lowered)
    if not words:
        return False
    return any(word in _COMMAND_SHAPES for word in words)


def suggest(text: str, *, limit: int = 3) -> list[Suggestion]:
    """The commands this line most likely meant.

    The list is empty when nothing is close enough.  An empty list is
    the honest answer for a line that is not a command attempt, and it
    is also the answer for a command attempt that matches nothing --
    in that case the caller says so rather than pretending.
    """

    request = str(text or "").strip()
    if not request:
        return []

    best: dict[str, tuple[float, str, str, str]] = {}

    for command in COMMANDS:
        candidates = [command.name, *command.phrases]
        for phrase in candidates:
            score, reason = _score(request, phrase)
            if score <= 0:
                continue
            current = best.get(command.name)
            if current is None or score > current[0]:
                best[command.name] = (score, phrase, command.title, reason)

    ranked = sorted(best.values(), key=lambda entry: -entry[0])
    found: list[Suggestion] = []
    for score, phrase, title, reason in ranked[:limit]:
        if score < FLOOR:
            continue
        command = next(item for item in COMMANDS if item.title == title)
        found.append(
            Suggestion(
                name=command.name,
                title=title,
                button=command.button,
                phrase=phrase,
                score=score,
                reason=reason,
            )
        )
    return found


def message(text: str, *, limit: int = 3) -> str:
    """What PUPA says when a command did not work out.

    The wording is short because the student is going to read it once,
    in the middle of doing something else, and act on it straight away.
    """

    found = suggest(text, limit=limit)
    if not found:
        return (
            "I did not understand that as a command.  Type **Help** to see "
            "everything I can do, or ask me a question in your own words."
        )
    best = found[0]
    lines = [
        f"I did not understand that one, but I think you meant **{best.title}** "
        f"({best.reason}).  Try: `{best.phrase}`"
    ]
    if len(found) > 1:
        others = ", ".join(f"**{item.title}**" for item in found[1:])
        lines.append(f"Other things I could do instead: {others}.")
    return "\n\n".join(lines)


__all__ = ["FLOOR", "Suggestion", "looks_like_a_command", "message", "suggest"]
