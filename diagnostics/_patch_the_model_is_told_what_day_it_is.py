"""The model is told what day it is, when the question asks about *when*.

"Which exam is next?" cannot be answered without knowing the day: the
schedules say "4 January 27" and "18 January 27", and which of them is
still to come is a comparison against today.  The model was given the
schedules and no date, and it answered with the one date it could
see -- or with none at all.

So the date of the day goes into the prompt -- but only when the
question asks about *when*, so that every other question's prompt
stays byte for byte what it was and the measured behaviour of the
corpus-only assistant does not move.

Run this once; it is atomic per file.
"""

from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(r"C:\Users\Rasel-HR\.minimax-agent\projects\campus-pu")

PROMPTS = ROOT / "campus_pu" / "llm" / "prompts.py"
ANSWERER = ROOT / "campus_pu" / "grounding" / "answerer.py"


PROMPTS_SIGNATURE_OLD = '''def build_grounded_prompt(
    question: str,
    sources: list[tuple[str, str]],
    conversation: str | None = None,
    multi_part: bool = False,
    heading_hint: str = "",
) -> str:
'''

PROMPTS_SIGNATURE_NEW = '''def build_grounded_prompt(
    question: str,
    sources: list[tuple[str, str]],
    conversation: str | None = None,
    multi_part: bool = False,
    heading_hint: str = "",
    today: str = "",
) -> str:
'''


PROMPTS_NOTE_OLD = '''    return (
        "SOURCES:\\n"
        f"{source_block}\\n"
        "END SOURCES\\n\\n"
'''

PROMPTS_NOTE_NEW = '''    # The day it is.  "Which exam is next?" cannot be answered without
    # it: the schedules say "4 January 27" and "18 January 27", and which of
    # them is still to come is a comparison against the day.  The model
    # was given the schedules and no date, and it answered with the one
    # date it could see -- or with none at all.
    #
    # It is given only when the question asks about *when*, so that
    # every other question's prompt stays byte for byte what it was.
    today_note = ""
    if today:
        today_note = (
            f" Today is {today}. When the question asks which of several "
            "things comes next, or which one is still to come, compare the "
            "dates in the sources with today's date and answer with the one "
            "that has not happened yet."
        )

    return (
        "SOURCES:\\n"
        f"{source_block}\\n"
        "END SOURCES\\n\\n"
'''


PROMPTS_INSTRUCTIONS_OLD = '''        f"{personal_note}{external_note}{multi_part_note}{heading_note}"
'''

PROMPTS_INSTRUCTIONS_NEW = '''        f"{personal_note}{external_note}{multi_part_note}{heading_note}{today_note}"
'''


ANSWERER_IMPORT_OLD = '''import re
import time
from dataclasses import dataclass, field
'''

ANSWERER_IMPORT_NEW = '''import re
import time
from dataclasses import dataclass, field
from datetime import datetime
'''


ANSWERER_HELPERS_OLD = '''def _looks_like_refusal(text: str) -> bool:
'''

ANSWERER_HELPERS_NEW = '''def _today_line() -> str:
    """Today, in words that can be compared with a date in a table.

    "Wednesday 2 December 2026" -- the schedules in the corpus say
    "4 January 27" and "18 January 27", and the model has to see both to say
    which one of them is still to come.
    """

    return " ".join(datetime.now().strftime("%A %d %B %Y").split())


def _asks_when(question: str) -> bool:
    """Is this a question about *when* something is?

    "Which exam is next" is a question about exams and about the dates
    they fall on.  It needs the date of the day, and it is a question
    that the gate must not refuse because no document says "next".
    """

    return any(
        token in ORDER_WORDS for token in tokenize(question, stem_words=False)
    )


def _looks_like_refusal(text: str) -> bool:
'''


ANSWERER_CALL_OLD = '''        multi_part = question_has_parts(question)
        prompt = build_grounded_prompt(
            model_question,
            labelled,
            conversation_block or None,
            multi_part=multi_part,
            heading_hint=heading_hint,
        )
'''

ANSWERER_CALL_NEW = '''        multi_part = question_has_parts(question)
        # The day it is, when the question asks about *when*.
        today = _today_line() if _asks_when(question) else ""
        prompt = build_grounded_prompt(
            model_question,
            labelled,
            conversation_block or None,
            multi_part=multi_part,
            heading_hint=heading_hint,
            today=today,
        )
'''


def splice(path: pathlib.Path, pairs: list[tuple[str, str]]) -> bool:
    """Apply the pairs to one file, or write nothing at all to it."""

    raw = path.read_bytes().decode("utf-8")
    crlf = "\r\n" in raw
    text = raw.replace("\r\n", "\n")
    for old, new in pairs:
        if text.count(old) != 1:
            print(f"  {path.name}: the text was not found ({old[:50]!r})")
            return False
        text = text.replace(old, new, 1)
    if crlf:
        text = text.replace("\n", "\r\n")
    path.write_bytes(text.encode("utf-8"))
    print(f"  {path.name}: done")
    return True


def main() -> int:
    if "def _today_line()" in ANSWERER.read_bytes().decode("utf-8"):
        print("already done")
        return 0
    print("the model is told what day it is:")
    if not splice(
        PROMPTS,
        [
            (PROMPTS_SIGNATURE_OLD, PROMPTS_SIGNATURE_NEW),
            (PROMPTS_NOTE_OLD, PROMPTS_NOTE_NEW),
            (PROMPTS_INSTRUCTIONS_OLD, PROMPTS_INSTRUCTIONS_NEW),
        ],
    ):
        return 1
    if not splice(
        ANSWERER,
        [
            (ANSWERER_IMPORT_OLD, ANSWERER_IMPORT_OLD.replace(
                "from dataclasses import dataclass, field\n",
                "from dataclasses import dataclass, field\nfrom datetime import datetime\n",
            )),
            (ANSWERER_HELPERS_OLD, ANSWERER_HELPERS_NEW),
            (ANSWERER_CALL_OLD, ANSWERER_CALL_NEW),
        ],
    ):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
