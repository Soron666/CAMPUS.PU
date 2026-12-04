"""The model is told what PUPA can do, so its offer is one of hers.

The model was asked "what would this student usefully ask next?" and it
answered "Do I qualify for the Mid Exam Makeup Assignment?" to the line
"what is my cgp" -- a question about something else entirely, and not
the offer the student wanted.

So the model is now told:

* the **commands** PUPA can run, so that an offer for a line the
  assistant already has is that command's question, in the student's own
  words;
* that the question it writes must answer the line the student wrote,
  and never a different question.

Usage:
    python diagnostics/_patch_the_model_is_told_the_commands.py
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


def main() -> int:
    tailor = ROOT / "campus_pu" / "tailor.py"

    splice(
        tailor,
        '''Rules:
1. Write each question the way the student would type it.
2. Never invent a course code, a date, a mark, a teacher or a group.  Use only what the record gives you.
3. Give at most three questions, and no two that ask for the same thing.
4. Answer in the format below and nothing else.''',
        '''Rules:
1. The question you write must answer the line the student wrote -- the same thing, asked in a way the assistant can answer better.  Never offer a question about something else.
2. If one of the commands answers the line, offer that command's question, in the student's own words.
3. Write each question the way the student would type it.
4. Never invent a course code, a date, a mark, a teacher or a group.  Use only what the record gives you.
5. Give at most three questions, and no two that ask for the same thing.
6. Answer in the format below and nothing else.''',
        "the model answers the line the student wrote",
    )

    splice(
        tailor,
        '''def the_prompt(text: str, context: str) -> str:
    """The words the model is given."""

    return (
        "The student wrote this line:\\n"
        f"{text}\\n\\n"
        "Here is what is true about this student right now:\\n"
        f"{context}\\n\\n"
        "Write the questions this student would usefully ask next."
    )''',
        '''def the_commands() -> str:
    """The commands PUPA can run, so the offer can be one of them.

    A model asked "what would this student ask next?" and told nothing
    about the assistant answered "Do I qualify for the Mid Exam Makeup
    Assignment?" to the line "what is my cgp".  With the commands in
    front of it, the offer for that line is the CGPA command.
    """

    from . import commands as commands_api

    lines = []
    for command in commands_api.COMMANDS:
        phrases = ", ".join(command.phrases[:5])
        lines.append(f"- {command.title}: {phrases}")
    return "\\n".join(lines)


def the_prompt(text: str, context: str) -> str:
    """The words the model is given."""

    return (
        "The student wrote this line:\\n"
        f"{text}\\n\\n"
        "Here is what is true about this student right now:\\n"
        f"{context}\\n\\n"
        "These are the commands the assistant can run:\\n"
        f"{the_commands()}\\n\\n"
        "Write the questions this student would usefully ask next."
    )''',
        "the model is told the commands",
    )

    splice(
        tailor,
        '''    prompt = (
        "Here is what is true about this student right now:\\n"
        f"{context}\\n\\n"
        "Write the questions this student would usefully ask next."
    )''',
        '''    prompt = (
        "Here is what is true about this student right now:\\n"
        f"{context}\\n\\n"
        "These are the commands the assistant can run:\\n"
        f"{the_commands()}\\n\\n"
        "Write the questions this student would usefully ask next."
    )''',
        "the chips are written with the commands in front of them",
    )

    splice(
        tailor,
        '''LIVE_TIMEOUT_SECONDS = 3.0
LIVE_MINIMUM = 12''',
        '''LIVE_TIMEOUT_SECONDS = 4.0
LIVE_MINIMUM = 10''',
        "the strip is given a little more time",
    )

    print("done")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
