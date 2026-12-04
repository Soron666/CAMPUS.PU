"""A pushback is not a question about the weather.

The student read PUPA's list of what matters, said "that's wrong", and
was answered with "that is outside what I am here for".  The refusal was
technically true -- "that's wrong" names nothing of the university and
nothing of the record -- and it was useless: the student was talking
about the answer they had just read, and the answer to that is to look
again.

So two readings are added to the scope:

* a **pushback** -- "that's wrong", "that is not right" -- is about the
  last answer, and is never off topic;
* a request for **everything** -- "show all" -- is a request for the
  whole of a list, and is never off topic either.

Usage:
    python diagnostics/_patch_the_pushback_is_not_off_topic.py
"""

from __future__ import annotations

import pathlib
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = pathlib.Path(__file__).resolve().parents[1]


def splice(path: pathlib.Path, old: str, new: str, marker: str) -> None:
    """Put ``new`` in place of ``old``, keeping the file's own line endings."""

    raw = path.read_bytes()
    eol = b"\r\n" if b"\r\n" in raw else b"\n"
    old_bytes = old.replace("\n", eol.decode()).encode("utf-8")
    new_bytes = new.replace("\n", eol.decode()).encode("utf-8")
    if old_bytes not in raw:
        if new_bytes in raw:
            print(f"  already done: {path.name} ({marker})")
            return
        raise SystemExit(f"the text to replace is not in {path.name} ({marker})")
    if raw.count(old_bytes) > 1:
        raise SystemExit(f"the text to replace is not unique in {path.name} ({marker})")
    path.write_bytes(raw.replace(old_bytes, new_bytes, 1))
    print(f"  patched: {path.name} ({marker})")


RULES = '''#: The words a student uses to say that the last answer was wrong.
_COMPLAINT = re.compile(
    r"\\b(wrong|incorrect|mistaken|mistake|misread)\\b"
    r"|\\bnot\\s+(right|correct)\\b",
    re.IGNORECASE,
)

#: The words that ask for the whole of something rather than the first of
#: it.  "Show all" is the request a student makes when the answer held
#: "...and 25 more".
_EVERYTHING = (
    "show all",
    "show everything",
    "show me all",
    "show me everything",
    "see all",
    "see everything",
    "show the rest",
    "show me the rest",
    "list everything",
    "the whole list",
    "all of them",
)


def is_a_pushback(question: str) -> bool:
    """Is the student saying that the last answer was wrong?

    "That's wrong" is about the answer that came before it, and the
    answer to that is to look again -- not to tell the student that the
    question is outside what this assistant is for.

    A question is never a pushback: "is my cgpa wrong?" asks for
    something, and the student who asks it is answered normally.
    """

    text = (question or "").strip()
    if not text or "?" in text:
        return False
    return bool(_COMPLAINT.search(text))


def asks_for_everything(question: str) -> bool:
    """Is the student asking for the whole of something?

    "Show all" names nothing of the university and nothing of the
    record, and it asks for no fact, so without this rule it would be
    answered with the refusal that says the question is outside what
    this assistant is for -- which is the one answer that helps nobody.
    """

    folded = re.sub(r"\\s+", " ", (question or "").lower()).strip()
    return any(phrase in folded for phrase in _EVERYTHING)


'''


def main() -> int:
    scope = ROOT / "campus_pu" / "scope.py"

    splice(
        scope,
        '''#: The first person words that are pronouns before they are possessives.
FIRST_PERSON_WORDS = ("i", "me", "im", "i'm", "my", "mine", "myself")
''',
        '''#: The first person words that are pronouns before they are possessives.
FIRST_PERSON_WORDS = ("i", "me", "im", "i'm", "my", "mine", "myself")


''' + RULES,
        "the two new readings",
    )

    splice(
        scope,
        '''    if words & {"my", "mine", "myself"}:
        return False''',
        '''    if words & {"my", "mine", "myself"}:
        return False
    # The student is talking about the answer they have just read, or
    # asking for the whole of a list.  Neither is a question about the
    # weather, and neither may be answered with the refusal.
    if is_a_pushback(question) or asks_for_everything(question):
        return False''',
        "a pushback is not off topic",
    )

    print("done")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
