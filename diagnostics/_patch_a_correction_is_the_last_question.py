"""A correction is the last question, asked again.

The student typed **"this are lectures not assignment"** and was
answered with *"I could not find that in the Presidency University
documents I have"* -- the one answer that helps nobody.  It was not a
question about the university: it was the student saying that the list
they were given is the wrong list.

So a correction is now what it is:

* **it is recognised** -- it says what is wrong, and it says it about
  something the last answer said ("not assignments", "these are
  lectures");
* **it is narrow on purpose** -- "I do not have assignment 1" denies a
  word the last answer used, but it denies "have", which the last
  answer did not say.  That is a new question, and it is answered as
  one;
* **the last question is asked again**, and the thread is not shown to
  the model -- the thread holds the answer that was wrong, and the
  model copies the answer it can see.
"""

from __future__ import annotations

import pathlib

ROOT = pathlib.Path(r"C:\Users\Rasel-HR\.minimax-agent\projects\campus-pu")
CONVERSATION = ROOT / "campus_pu" / "conversation.py"
ANSWERER = ROOT / "campus_pu" / "grounding" / "answerer.py"
APP = ROOT / "campus_pu" / "api" / "app.py"

CONVERSATION_EDITS: list[tuple[str, str]] = [
    (
        '''def is_follow_up(question: str, *, has_history: bool = True) -> bool:
''',
        '''#: The words that say the last answer was not what the student
#: wanted.
_COMPLAINT_WORDS = frozenset(
    """
    wrong incorrectly incorrect mistake mistaken misread
    """.split()
)

#: The denials that say a thing is not what it was called.
_DENIAL = re.compile(r"\\b(?:not|no|never|n't)\\s+(\\w+)", re.IGNORECASE)


def is_correction(
    question: str,
    previous_question: str = "",
    previous_answer: str = "",
) -> bool:
    """Is this the student saying that the last answer was wrong?

    "this are lectures not assignment" is not a question about the
    university: it is the student saying that the list they were given
    is the wrong list.  It was refused with "I could not find that in
    the Presidency University documents I have", which is the one
    answer that helps nobody.

    A correction names a word of the last answer and says that the
    word is wrong -- either with a complaint word ("this is wrong") or
    by denying it ("not assignments").

    It is deliberately narrow.  "I do not have assignment 1" denies a
    word the last answer used, but it denies "have", which the last
    answer did not say: that is a new question, and it is answered as
    one.
    """

    text = (question or "").strip()
    if not text or "?" in text:
        return False
    if len(text.split()) > 16:
        return False
    words = set(content_tokens(text))
    if not words:
        return False
    earlier = set(content_tokens(f"{previous_question} {previous_answer}"))
    if not earlier:
        return False
    if not (words & earlier):
        return False
    if words & _COMPLAINT_WORDS:
        return True
    for match in _DENIAL.finditer(text):
        denied = set(content_tokens(match.group(1)))
        if denied & earlier:
            return True
    return False


def is_follow_up(question: str, *, has_history: bool = True) -> bool:
''',
    ),
    (
        '''from .textproc import content_tokens, tokenize
''',
        '''import re

from .textproc import content_tokens, tokenize
''',
    ),
]

ANSWERER_EDITS: list[tuple[str, str]] = [
    (
        '''        personal: Any = None,
        language: str = "",
    ) -> PreparedAnswer:
''',
        '''        personal: Any = None,
        language: str = "",
        again: bool = False,
    ) -> PreparedAnswer:
''',
    ),
    (
        '''        ``language`` is the language the answer has to be in, when the
        student asked for one: "give the reply in English" is the
        previous question asked again, and the answer is English even
        though the question was Bangla.
        """
''',
        '''        ``language`` is the language the answer has to be in, when the
        student asked for one: "give the reply in English" is the
        previous question asked again, and the answer is English even
        though the question was Bangla.

        ``again`` says the same thing without the language: the
        student is saying the last answer was wrong, and the last
        question is asked again.
        """
''',
    ),
    (
        '''            conversation_block = history.prompt_block()
            if language:
''',
        '''            conversation_block = history.prompt_block()
            if language or again:
''',
    ),
    (
        '''                # the system prompt all the while.  The turn being
                # replayed is the one being asked again -- so it does
                # not need to be shown twice.
''',
        '''                # the system prompt all the while.  The turn being
                # replayed is the one being asked again -- so it does
                # not need to be shown twice.
                #
                # A correction is the same thing: the last answer is
                # the one that is wrong, and the model copies the
                # answer it can see.
''',
    ),
    (
        '''        personal: Any = None,
        language: str = "",
    ) -> Answer:
''',
        '''        personal: Any = None,
        language: str = "",
        again: bool = False,
    ) -> Answer:
''',
    ),
    (
        '''        personal: Any = None,
        language: str = "",
    ) -> Iterator[dict[str, Any]]:
''',
        '''        personal: Any = None,
        language: str = "",
        again: bool = False,
    ) -> Iterator[dict[str, Any]]:
''',
    ),
    (
        '''            personal=personal,
            language=language,
        )
''',
        '''            personal=personal,
            language=language,
            again=again,
        )
''',
    ),
]

APP_EDITS: list[tuple[str, str]] = [
    (
        '''        replay = bilingual.replay_language(spoken)
        language = ""
        if replay and conversation.turns:
            previous = conversation.turns[-1].question
            if previous.strip() and previous.strip() != spoken.strip():
                language = replay
                spoken = previous
''',
        '''        replay = bilingual.replay_language(spoken)
        language = ""
        again = False
        if conversation.turns:
            last = conversation.turns[-1]
            previous = last.question
            if replay and previous.strip() and previous.strip() != spoken.strip():
                language = replay
                spoken = previous
                again = True
            elif is_correction(spoken, last.question, last.answer):
                # The student is saying that the last answer was
                # wrong.  The last question is asked again.
                spoken = previous
                again = True
''',
    ),
    (
        '''                personal=personal,
                language=language,
            ):
''',
        '''                personal=personal,
                language=language,
                again=again,
            ):
''',
    ),
    (
        '''                    conversation.add(
                        spoken if language else question,
''',
        '''                    conversation.add(
                        spoken if again else question,
''',
    ),
    (
        '''from ..conversation import Conversation, ConversationStore
''',
        '''from ..conversation import Conversation, ConversationStore, is_correction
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
    if not patch(CONVERSATION, CONVERSATION_EDITS, "def is_correction("):
        return 1
    if not patch(ANSWERER, ANSWERER_EDITS, "again: bool = False,"):
        return 1
    return 0 if patch(APP, APP_EDITS, "again = False") else 1


if __name__ == "__main__":
    raise SystemExit(main())
