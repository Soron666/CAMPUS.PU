"""A replay does not show the thread it is replaying.

The replay asks for English and rule 6 says English, and the answer
came back in Bangla.  The four ways of asking it say which of the two
was the cause:

    alone                 -> English
    with the conversation -> English
    with the record       -> English
    with both             -> Bangla

The thread holds the **previous Bangla answer**, and the model copies
the answer it can see.  So the replay does not show the thread: the
turn being replayed is the one being asked again, and its answer is
the very thing the student has asked to have in another language.
"""

from __future__ import annotations

import pathlib

ROOT = pathlib.Path(r"C:\Users\Rasel-HR\.minimax-agent\projects\campus-pu")
ANSWERER = ROOT / "campus_pu" / "grounding" / "answerer.py"

EDITS: list[tuple[str, str]] = [
    (
        '''        if history is not None and history.has_history:
            follow_up = is_follow_up(question, has_history=True)
            conversation_block = history.prompt_block()
''',
        '''        if history is not None and history.has_history:
            follow_up = is_follow_up(question, has_history=True)
            conversation_block = history.prompt_block()
            if language:
                # A replay does not show the thread it is replaying.
                #
                # The thread holds the previous answer, in the language
                # the student is asking to leave, and the model copies
                # the answer it can see: the replay of a Bangla answer
                # came back in Bangla, with the English rule sitting in
                # the system prompt all the while.  The turn being
                # replayed is the one being asked again -- so it does
                # not need to be shown twice.
                conversation_block = ""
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
        return False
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
    return 0 if patch(ANSWERER, EDITS, "A replay does not show the thread") else 1


if __name__ == "__main__":
    raise SystemExit(main())
