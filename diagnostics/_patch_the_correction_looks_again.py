"""A pushback is answered by looking again, and the whole of it.

The student read the list of what matters, said "that's wrong", and was
answered with the refusal that says the question is outside what this
assistant is for.  Two things are done about it:

* a command may now say what the **whole** of its answer is, and a
  student who pushes back on a list is shown the whole of it -- the
  eight lines that were on the screen are a preview, and what the
  student is objecting to is most often what the preview left out;
* a notice with no address of its own opens **the panel**, where the
  thing it is about is on the list.

Usage:
    python diagnostics/_patch_the_correction_looks_again.py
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
    commands = ROOT / "campus_pu" / "commands.py"
    app = ROOT / "campus_pu" / "api" / "app.py"

    # -- a command may know what the whole of its answer is -----------------
    splice(
        commands,
        '''    run: Callable[[Records], CommandResult]
    #: True when the command needs no account of the student's own.''',
        '''    run: Callable[[Records], CommandResult]
    #: What the answer is when the student asks for the whole of it --
    #: "show all", or a pushback on an answer that was cut short.  A
    #: command that shows everything already has no need of one.
    full: Callable[[Records], CommandResult] | None = None
    #: True when the command needs no account of the student's own.''',
        "a command may know the whole of its answer",
    )

    splice(
        commands,
        '''        description="The things worth your attention, and why they are there.",
        run=_important,
    ),''',
        '''        description="The things worth your attention, and why they are there.",
        run=_important,
        full=_important_full,
    ),''',
        "the list knows the whole of itself",
    )

    # -- the chat reads the pushback ---------------------------------------
    splice(
        app,
        '''from ..config import Settings
from ..conversation import Conversation, ConversationStore, is_correction''',
        '''from ..config import Settings
from ..conversation import Conversation, ConversationStore, is_correction
from .. import scope''',
        "the scope is read here",
    )

    splice(
        app,
        '''        language = ""
        again = False
        correction = False''',
        '''        language = ""
        again = False
        correction = False
        pushback = False''',
        "the pushback is noticed",
    )

    splice(
        app,
        '''                spoken = previous
                again = True
                correction = True''',
        '''                # A student who says "that is wrong" is objecting to
                # the answer they were given.  The answer to that is
                # the whole of it, and not the preview of it.
                pushback = scope.is_a_pushback(spoken)
                spoken = previous
                again = True
                correction = True''',
        "the pushback is read before the question is replaced",
    )

    splice(
        app,
        '''                    if records is not None:
                        result = command.run(records)''',
        '''                    if records is not None:
                        # A pushback on a list is answered with the
                        # whole of it: the lines that were on the
                        # screen are a preview, and what the student is
                        # objecting to is most often what the preview
                        # left out.
                        if pushback and command.full is not None:
                            result = command.full(records)
                        else:
                            result = command.run(records)''',
        "the pushback is answered with the whole list",
    )

    # -- a notice with no address opens the panel ---------------------------
    splice(
        app,
        '''        try:
            found = accounts.resolver(user).notices()
        except Exception:  # noqa: BLE001 - a fault is not a notice
            found = []
        return {"notices": found, "signed_out": False}''',
        '''        try:
            found = accounts.resolver(user).notices()
        except Exception:  # noqa: BLE001 - a fault is not a notice
            found = []
        # A notice with no address of its own still opens something: the
        # panel, where the thing it is about is on the list.  A notice
        # the student cannot open is a notice the student has to go and
        # look for.
        panel = str(request.base_url).rstrip("/") + "/#pupa"
        for notice in found:
            if not str(notice.get("url") or "").strip():
                notice["url"] = panel
        return {"notices": found, "signed_out": False}''',
        "every notice opens something",
    )

    print("done")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
