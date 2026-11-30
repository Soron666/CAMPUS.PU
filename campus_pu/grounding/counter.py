"""An answer that asks the student a question back.

What went wrong
---------------
The student asked a question and got a question back.

"Which batch do you mean -- Day, Weekend or Evening?" is a reasonable
question to ask a person.  It is not a reasonable answer to give a
student who has already said "the BSc in CSE programme" and who is
reading the answer on a phone.  The passages in front of the model held
the three batches; the model asked which one it wanted and gave the
student nothing.

So a counter-question is treated here as a **non-answer**, the same way
a refusal is: it is not what the student asked for, and the paths that
answer a question the model did not answer -- the passage of the
student's own document, the record's own note, the second attempt with
the passages pointed at -- are the paths that answer it.

How one is recognised
---------------------
An answer cites: it carries a label such as ``[S1]`` or ``[P2]``.  A
question back does not, because it is not about the passages.  So the
test is two-part: the text ends with a question mark, **and** it cites
nothing.

A sentence that ends a longer answer with a question -- "Your exam is on
the 18th. Which other courses do you want?" -- cites, so it is left
alone: it is an answer with a follow-up in it, which is a good thing
to have.
"""

from __future__ import annotations

import re

#: A citation label in the text: [S1], [P2], [E3].
_CITATION = re.compile(r"\[[SEP]\d+\]")

#: A sentence that is an acknowledgement and not an answer.
_ACKNOWLEDGEMENT = frozenset(
    {
        "sure", "sure.", "of course", "of course.", "certainly", "certainly.",
        "right", "right.", "okay", "okay.", "ok", "ok.", "yes", "yes.",
    }
)

#: The sentences of a text.
_SENTENCE = re.compile(r"(?<=[.!?])\s+")


def has_citation(text: str) -> bool:
    """Does the text cite a source?"""

    return bool(_CITATION.search(text or ""))


def _sentences(text: str) -> list[str]:
    """The sentences of a text, without the acknowledgements."""

    parts = [part.strip() for part in _SENTENCE.split(text or "") if part.strip()]
    while parts and parts[0].lower() in _ACKNOWLEDGEMENT:
        parts = parts[1:]
    return parts


def is_counter_question(text: str) -> bool:
    """Is this a question back to the student rather than an answer?

    The test is the one above: it ends in a question mark, it cites
    nothing, and **every** sentence in it is a question -- so there is no
    answer in it, only the question.

    An answer that happens to end with a question is left alone: "Your
    exam is on the 18th. Which other courses do you want to see?" answers
    and then offers to go on, and that is a good answer.
    """

    stripped = (text or "").strip()
    if not stripped:
        return False
    if has_citation(stripped):
        return False
    if not stripped.endswith("?"):
        return False
    sentences = _sentences(stripped)
    if not sentences:
        return False
    return all(sentence.endswith("?") for sentence in sentences)


def counter_note(text: str) -> str:
    """What to tell the student about the question that was asked back."""

    return (
        "The model asked a question back instead of answering: "
        + (text or "").strip()[:200]
    )
