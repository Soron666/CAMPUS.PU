"""Matching a question against the student's own things.

Why this exists
---------------

"Did they post the lab manual?" is answered by a message from three days
ago, in a group the student is in.  The question says neither "WhatsApp"
nor "message", so the phone was never read, and the answer came from the
university's own pages -- or was refused for not being in them.

So the student's own things are matched on their **contents**.  A question
that matches a message is a question about that message, and the message
is shown.

The rule is deliberately strict, because the other mistake is the worse
one: a question the corpus answers well must not be answered from a
coincidence in a group chat.  So a thing matches a question only when it
holds **half** of the question's content words and at least **two** of
them.

"What is the fee for CSE322?" holds two words, and a message has to hold
both of them.  "Did they post the lab manual?" holds three, and a message
has to hold two of them -- one word in common is a coincidence, two is a
subject, three is the same question asked again.
"""

from __future__ import annotations

from typing import Any, Callable, Iterable, Sequence

from .textproc import content_tokens

#: How many of the question's words a thing has to hold.
#: One is a coincidence; two is a subject.
MIN_SHARED = 2

#: How much of the question a thing has to hold, as a share of the
#: question's content words.
MIN_SHARE = 0.5


def words_of(text: str) -> set[str]:
    """The words of a text that carry meaning.

    The same words the retriever counts, so that a question and a message
    meet on the same terms: "post" and "posted" are one word, and
    "lab" and "labs" are one word.
    """

    return {token for token in content_tokens(text or "") if len(token) > 1}


def shared_words(question: str, text: str) -> set[str]:
    """The words the question and the text have in common."""

    return words_of(question) & words_of(text)


def matches(question: str, text: str) -> bool:
    """Does this text answer this question?

    The text has to hold **half** of the question's content words and at
    least **two** of them.  A question of one word -- "attendance?" --
    cannot be matched this way: one word is too little to tell a subject
    from a coincidence, and the topic words already carry that case.
    """

    wanted = words_of(question)
    if len(wanted) < MIN_SHARED:
        return False
    shared = wanted & words_of(text)
    if len(shared) < MIN_SHARED:
        return False
    return len(shared) / len(wanted) >= MIN_SHARE


def best(
    question: str,
    items: Sequence[Any],
    text_of: Callable[[Any], str],
    limit: int = 12,
) -> list[tuple[float, Any]]:
    """The items that match the question, the best match first.

    The score is the share of the question's words the item holds, so the
    item that says the most of what was asked comes first.  The order the
    items came in is kept between two items of the same score, because a
    newer message is the more useful one and the record is kept newest
    first.
    """

    wanted = words_of(question)
    if not wanted:
        return []
    scored: list[tuple[float, int, Any]] = []
    for index, item in enumerate(items):
        shared = wanted & words_of(text_of(item))
        if not shared:
            continue
        score = len(shared) / len(wanted)
        scored.append((score, index, item))
    scored.sort(key=lambda row: (-row[0], row[1]))
    return [(score, item) for score, _index, item in scored[:limit]]


def matches_any(question: str, texts: Iterable[str]) -> bool:
    """Does anything in here answer this question?"""

    return any(matches(question, text) for text in texts)
