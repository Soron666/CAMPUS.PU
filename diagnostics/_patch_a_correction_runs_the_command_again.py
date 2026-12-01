"""A correction of a command is the command, done again.

The student asked "What assignments do I have?" and was given a list of
fifteen things, twelve of them lectures.  Then they said **"this are
lectures not assignment"** and got *"I could not find that in the
Presidency University documents I have"* -- the one answer that helps
nobody.

So a correction is now understood, and it is answered **accordingly**:

* if the last answer was a **command's** -- a list written in code from
  the account's own connections -- the command is done again, and the
  answer is the command's answer.  The list is now the right list: a
  lecture is not an assignment;
* if the last answer was the **model's**, the last question is asked
  again, and the thread is not shown to the model -- the thread holds
  the answer that was wrong, and the model copies the answer it can
  see.

Both are the same rule: the student is correcting the last answer, so
the last answer is made again, properly.
"""

from __future__ import annotations

import pathlib

ROOT = pathlib.Path(r"C:\Users\Rasel-HR\.minimax-agent\projects\campus-pu")
APP = ROOT / "campus_pu" / "api" / "app.py"

EDITS: list[tuple[str, str]] = [
    # The correction is noticed, and the question it corrects is kept.
    (
        '''            elif is_correction(spoken, last.question, last.answer):
                # The student is saying that the last answer was
                # wrong.  The last question is asked again.
                spoken = previous
                again = True
''',
        '''            elif is_correction(spoken, last.question, last.answer):
                # The student is saying that the last answer was
                # wrong.  The last question is asked again -- and if
                # that question was a command, the command is done
                # again, so the answer is the command's answer and not
                # a model's reading of it.
                spoken = previous
                again = True
                correction = True
''',
    ),
    (
        '''        language = ""
        again = False
''',
        '''        language = ""
        again = False
        correction = False
''',
    ),
    # The command is done again, and its answer is the answer.
    (
        '''            # The personal evidence is collected here, inside the
            # generator, so the response starts immediately and the
            # student sees the sources before the answer is written.
''',
        '''            if correction:
                # The last answer was a command's, and the student is
                # saying it was wrong.  The command is done again.
                #
                # "What assignments do I have?" was answered with a
                # list that held the lectures as well, and "these are
                # lectures not assignments" was the student saying so.
                # The answer is the command's answer, made again.
                from .. import commands

                command = commands.match(spoken)
                if command is not None:
                    try:
                        records = (
                            accounts.resolver(user).command_records()
                            if user is not None
                            else _empty_records()
                        )
                    except Exception as error:  # noqa: BLE001 - said to the student
                        records = None
                        failure = str(error)
                    if records is not None:
                        result = command.run(records)
                        sources = [
                            {
                                "label": result.source or "your own record",
                                "document": result.title,
                                "snippet": "",
                                "authority": "personal",
                            }
                        ]
                        answer = {
                            "question": spoken,
                            "answer": result.text,
                            "sources": sources,
                            "citations": {},
                            "refused": False,
                            "personal": True,
                        }
                        conversation.add(spoken, result.text, False, sources)
                        _remember_conversation(user, payload.session_id, conversation)
                        yield _sse("meta", {"sources": sources})
                        yield _sse("done", {"answer": answer})
                        return
                    yield from _answer_events(
                        f"Your own record could not be read: {failure}"
                    )
                    return

            # The personal evidence is collected here, inside the
            # generator, so the response starts immediately and the
            # student sees the sources before the answer is written.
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
    return 0 if patch(APP, EDITS, "correction = True") else 1


if __name__ == "__main__":
    raise SystemExit(main())
