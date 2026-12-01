"""Add the last paragraph to the commit message.

The bundle check was part of this change: the accounts moved to one place
on the machine, and the check made its throwaway account there, so the
second run of the check found that account already made and every
personal layer check fell with it.  It also read the doctor's *answers*
as if they were complaints.  Both are fixed, and the commit should say
so.
"""

from __future__ import annotations

import pathlib

PATH = pathlib.Path(
    r"C:\Users\Rasel-HR\.minimax-agent\projects\campus-pu\diagnostics\_commit_message.txt"
)

MARKER = "And the bundle check itself, which the shared accounts broke"

ADDITION = """
And the bundle check itself, which the shared accounts broke.  The check
made its throwaway account in the student's own place -- so the second
run of the check found that account already there and refused to make it
again, and every personal layer check fell with it -- and it read the
doctor's *answers* as if they were complaints, because an answer is
markdown and carries its own "- " bullets: a bundle whose doctor said
"everything checks out" failed with the doctor's own answer about the
credit hours.  The complaints are now read from under the PROBLEMS
heading, and the check gets an accounts place of its own, so the bundle
is checked the way a new student finds it -- no key, no account, no
connection -- and nothing is left behind.  The account that had already
got into the student's place was taken back out of it.
"""


def main() -> int:
    text = PATH.read_bytes().decode("utf-8").replace("\r\n", "\n")
    if MARKER in text:
        print("already done")
        return 0
    text = text.rstrip("\n") + "\n" + ADDITION
    PATH.write_bytes(text.encode("utf-8"))
    print("the commit message is now", len(text), "characters")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
