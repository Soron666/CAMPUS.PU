"""A word the student spelled differently is the same word.

Students type "couse" for "course", "semister" for "semester" and
"scheuled" for "scheduled".  Refusing the question over the spelling
is refusing an answer the corpus holds, and the student is left
thinking the assistant does not know what a semester is.

So a question is read twice.  The first reading is the question as it
was typed.  The second reading adds the corpus word each unknown word
was most likely meant to be -- and only when the corpus word is close
enough to be the same word and clear enough to be *that* word.

Four rules keep this from turning into a guessing machine.

**A word the corpus holds is left alone.**  "register" is in the
corpus, so "register" is what the student meant.  The repair only ever
touches a word the corpus has never seen, which is the definition of a
misspelling rather than a different word.

**The replacement has to be close.**  "couse" is one letter away from
"course" and three letters away from "coursework", and the first is
the answer.  The bar is deliberately high: a word of five letters or
more, at most two letters different.

**The replacement has to be clear.**  "couse" is one letter away from
"house" and from "close" as well, and guessing between them would
retrieve the wrong document.  So the corpus word has to be
*unambiguously* the best: the commonest word at the smallest distance,
and common enough by far that the choice is not a coin toss.  A word
with several equally close candidates is left as it is.

**The corpus decides.**  The vocabulary is the index's own, with the
number of passages each word appears in, so a suggestion is always a
word the corpus can be asked about, and the commonest of the close
words is the one a misspelling of it most likely meant.

The repair works on the *stems*, because that is the space the index
holds: the index has "schedul" and the question "scheuled" stems to
"scheul", and one letter is the distance between them.
"""

from __future__ import annotations

import difflib
import re
from typing import Iterable, Mapping

from .textproc import STOPWORDS, stem

#: The shortest word that may be repaired.  Below this, one letter is
#: most of the word, and "cat" is three edits away from half the
#: vocabulary.
_MIN_WORD = 5

#: How many letters may differ between the two words.  "centre" and
#: "center" differ by one; "schedule" and "scheduled" differ by two.
_MAX_DISTANCE = 2

#: How many letters may differ when the **question itself** is repaired.
#:
#: One typo is a typo.  Two edits are either two mistakes or a different
#: word, and the question the model reads cannot be a different question:
#: "What is the weather in Dhaka today?" was asked as "What is the water
#: in Dhaka today?", because the corpus holds no "weather" -- it is a
#: university corpus -- and it holds "water", two letters away.  The
#: model then reported, faithfully, that it could not find the weather
#: in Dhaka, because it had been asked about the water.
#:
#: The retrieval may still widen the search by two letters: a wrong extra
#: passage costs nothing, and a wrong extra *question* costs the answer.
_MODEL_MAX_DISTANCE = 1

#: How common a corpus word must be before it may be suggested.  A word
#: that appears in two passages of four hundred is a coincidence, not
#: a word the student meant.
_MIN_FREQUENCY = 2

#: How much commoner the best candidate must be than the runner-up
#: before the choice counts as clear.  Five times is not a rule of
#: arithmetic; it is the point at which "the commonest of the close
#: words" stops being a tie.
_CLEARNESS = 5.0

#: How many candidates are considered at all.  The vocabulary is a few
#: thousand words and the nearest ones are all that matter.
_MAX_CANDIDATES = 16


def word_distance(left: str, right: str) -> int:
    """How many letters differ between two words.

    It is an edit distance with a transposition counted as one edit,
    because a swapped pair of letters is the most common way a word is
    typed wrong: "recieve" for "receive", "adress" for "address".

    The words are short -- a word of five letters or more, and within
    two letters of the same length -- so the table is small and the
    cost does not matter.
    """

    if left == right:
        return 0
    if not left:
        return len(right)
    if not right:
        return len(left)

    rows = len(left) + 1
    columns = len(right) + 1
    table = [[0] * columns for _ in range(rows)]

    for i in range(rows):
        table[i][0] = i
    for j in range(columns):
        table[0][j] = j

    for i in range(1, rows):
        for j in range(1, columns):
            cost = 0 if left[i - 1] == right[j - 1] else 1
            table[i][j] = min(
                table[i - 1][j] + 1,        # a deletion
                table[i][j - 1] + 1,        # an insertion
                table[i - 1][j - 1] + cost,  # a substitution
            )
            if (
                i > 1
                and j > 1
                and left[i - 1] == right[j - 2]
                and left[i - 2] == right[j - 1]
            ):
                # A transposition: "ie" written as "ei" is one mistake,
                # not two.
                table[i][j] = min(table[i][j], table[i - 2][j - 2] + 1)

    return table[-1][-1]


class Vocabulary:
    """The words the corpus holds, how common each is, and the repair
    of the ones it does not.

    The vocabulary is the index's own, so a suggestion is always a word
    the corpus can be asked about.  The words are held by length and by
    first letter, because two words that are the same word are close in
    both, and those two filters turn a scan of three thousand words
    into a scan of a handful.
    """

    def __init__(
        self,
        words: Iterable[str] | None = None,
        frequencies: Mapping[str, int] | None = None,
    ) -> None:
        self._frequency: dict[str, int] = {}
        self._by_length: dict[int, list[str]] = {}
        self._by_initial: dict[tuple[int, str], list[str]] = {}

        if frequencies:
            for word, count in frequencies.items():
                self.add(word, int(count))
        for word in words or ():
            self.add(word)

    def add(self, word: str, frequency: int = 1) -> None:
        word = (word or "").strip().lower()
        if not word:
            return
        if word not in self._frequency:
            self._by_length.setdefault(len(word), []).append(word)
            self._by_initial.setdefault((len(word), word[0]), []).append(word)
        self._frequency[word] = max(self._frequency.get(word, 0), frequency)

    def __contains__(self, word: object) -> bool:
        return str(word or "").strip().lower() in self._frequency

    def __len__(self) -> int:
        return len(self._frequency)

    def frequency(self, word: str) -> int:
        return self._frequency.get((word or "").strip().lower(), 0)

    def words(self) -> list[str]:
        return sorted(self._frequency)

    def _candidates(self, word: str) -> list[str]:
        """The words that could be the one that was meant.

        A typo almost always keeps its first letter -- "couse" for
        "course", "scheuled" for "scheduled" -- so the words that start
        the same way are looked at first, and the rest are only looked
        at when those give nothing.
        """

        pool: list[str] = []
        for length in range(len(word) - _MAX_DISTANCE, len(word) + _MAX_DISTANCE + 1):
            pool.extend(self._by_initial.get((length, word[0]), ()))

        if len(pool) < _MAX_CANDIDATES:
            # Too few to choose from: widen to every word of a close
            # length, in case the first letter is the letter that was
            # typed wrong.
            for length in range(
                len(word) - _MAX_DISTANCE, len(word) + _MAX_DISTANCE + 1
            ):
                for candidate in self._by_length.get(length, ()):
                    if candidate not in pool:
                        pool.append(candidate)

        if not pool:
            return []

        scored: list[tuple[float, str]] = []
        for candidate in pool:
            ratio = difflib.SequenceMatcher(None, word, candidate).ratio()
            if ratio >= 0.5:
                scored.append((ratio, candidate))
        # The commonest first among the similar, so the candidates that
        # survive the cut are the ones worth measuring.
        scored.sort(key=lambda item: (-item[0], -self._frequency[item[1]]))
        return [candidate for _, candidate in scored[:_MAX_CANDIDATES]]

    def repair(self, word: str, *, max_distance: int = _MAX_DISTANCE) -> str:
        """The corpus word this word was most likely meant to be.

        The word itself is returned when there is nothing better: a
        word the corpus holds is already right, and a word nothing
        matches is a word the corpus does not know, and saying so is
        better than guessing.

        ``max_distance`` is how many letters may differ.  The retrieval
        widens the search by two; the question the model reads is
        repaired by one, because a question cannot be rewritten into a
        different question.
        """

        word = (word or "").strip().lower()
        if not word or word in self._frequency:
            return word
        if len(word) < _MIN_WORD:
            return word
        if not word.isalpha():
            # A code, a number or a date is not a misspelled word.
            return word
        if word in STOPWORDS:
            # "which" is a word of the language and not a misspelling
            # of anything.  It is absent from the index only because
            # the index drops the stop words, and repairing it would
            # turn a question into a different question.
            return word

        best = ""
        best_distance = max_distance + 1
        best_frequency = 0
        runner_up = 0

        # Every close candidate is measured first, and the smallest
        # distance is decided afterwards.  Deciding as the candidates
        # arrive would let a rare word seen first win over a commoner
        # word seen later at the same distance.
        measured: list[tuple[int, int, str]] = []
        for candidate in self._candidates(word):
            distance = word_distance(word, candidate)
            if distance > max_distance:
                continue
            frequency = self._frequency[candidate]
            if frequency < _MIN_FREQUENCY:
                continue
            measured.append((distance, frequency, candidate))

        if not measured:
            return word

        best_distance = min(item[0] for item in measured)
        closest = [item for item in measured if item[0] == best_distance]
        closest.sort(key=lambda item: -item[1])
        best = closest[0][2]
        best_frequency = closest[0][1]
        runner_up = closest[1][1] if len(closest) > 1 else 0

        if not best:
            return word
        if len(closest) == 1:
            # There is exactly one word at the smallest distance, so
            # there is no choice to be unsure about.  The ambiguity rule
            # below is about a coin toss between two close words, and a
            # single candidate cannot be a coin toss -- demanding that
            # it also be common refused "requirment" -> "requirement",
            # which is one letter away and the only word in the corpus
            # that could have been meant.
            return best
        if best_frequency < _CLEARNESS * max(runner_up, 1):
            # Two close words are both common enough that the choice
            # is a coin toss, and a coin toss retrieves the wrong
            # document.
            return word
        return best

    def repair_text(self, text: str) -> str:
        """The question, with its misspellings put right.

        The repair that the retrieval already does -- the query is
        widened with the corpus word the student probably meant -- is
        done here for the **question the model is given**.

        Because the model reads the question as well as the passages, a
        misspelling is not only a retrieval problem.  "What is the
        requirment for taking admission?" was refused with the answer
        sitting in the passages, because the model could not read the
        question: "requirment" is not a word, and a model that cannot
        read the question decides it does not know what is being asked
        and declines.  Spelled correctly, the very same passages were
        answered.

        Only the words are touched, and only a word the corpus does not
        hold is ever replaced.  The punctuation, the numbers, the
        course codes and the Bangla are left exactly as they were, and
        the student's own question is what the student is shown.
        """

        if not text:
            return text

        def fix(match: re.Match[str]) -> str:
            word = match.group(0)
            repaired = self.repair(word, max_distance=_MODEL_MAX_DISTANCE)
            if repaired == word.lower():
                return word
            # Keep the capitalisation the student used.
            if word[:1].isupper():
                return repaired[:1].upper() + repaired[1:]
            return repaired

        return re.sub(r"[A-Za-z]{3,}", fix, text)

    def expand(self, tokens: Iterable[str]) -> list[str]:
        """The tokens, each followed by the word it was probably meant
        to be when the corpus does not hold it.

        The original token is kept: the repair is an addition, so a
        word that was right is still there and a word that was wrong
        is still there too.  Only the retrieval sees the addition --
        the gate still judges the words the student actually used.

        The repaired word is **stemmed** before it is handed on, because
        the index holds stems.  The vocabulary itself holds the words as
        they are written, because that is what a distance can be
        measured against: "requirment" is one letter from
        "requirement" and three letters from the stem "require", and a
        repair that only ever saw the stem would refuse to repair it.
        """

        out: list[str] = []
        for token in tokens:
            out.append(token)
            repaired = self.repair(token)
            if repaired != token:
                out.append(stem(repaired))
        return out


def build_vocabulary(frequencies: Mapping[str, int]) -> Vocabulary:
    """A vocabulary out of a word -> frequency count."""

    return Vocabulary(frequencies=frequencies)
