"""Record the phone's rules in the rule book.

What was learned the hard way, in three rules:

* a phone belongs to an **account**, and the messages in it are that
  account's and nobody else's;
* a bridge that is running but has not spoken yet is **starting**, and
  saying otherwise is the kind of lie that stops the code arriving;
* the bridge is **watched**, and the phone has a **clock of its own**,
  because a message in a group chat is a question being asked now.

The file is CRLF and stays CRLF.

Run this once; it is atomic per file.
"""

from __future__ import annotations

import pathlib
import sys

TARGET = pathlib.Path(
    r"C:\Users\Rasel-HR\.minimax-agent\projects\campus-pu\AGENTS.md"
)

MARKER = "135. **The phone belongs to an account."

OLD = """    read from under the `PROBLEMS` heading, not from every line that
    begins with a dash.


## Things that are known to be awkward
"""

NEW = """    reads from under the `PROBLEMS` heading, not from every line that
    begins with a dash.
135. **The phone belongs to an account.** The linked phone is recorded
    against the account that scanned the code, and its messages are read
    for that account and for no other -- a phone is somebody's own, and
    the messages in it are theirs. Its home is beside the accounts, so a
    link follows the account from one copy of CAMPUS.PU to the next, and
    a session that was already linked is moved rather than asked for
    again.
136. **A bridge that is running but has not spoken yet is starting.**
    The library the bridge loads takes ten seconds, so for ten seconds
    there is no code and no answer. Saying "not started" then is a lie,
    and it is the kind of lie that stops the panel asking again -- so
    the code arrives at nobody. The request starts the bridge and
    answers at once; the panel asks every two and a half seconds.
137. **The bridge is watched, and the phone has a clock of its own.** A
    bridge is a child process, and child processes die for reasons that
    have nothing to do with the service, so the bridge is started again
    when it is found dead -- the session is on disk, so it comes back by
    itself. The phone is read every few seconds rather than every five
    minutes, because a message in a group chat is a question being asked
    now, and the point of linking a phone is that PUPA hears about it
    while the conversation is going on.


## Things that are known to be awkward
"""


def main() -> int:
    raw = TARGET.read_bytes().decode("utf-8")
    if MARKER in raw:
        print("already done")
        return 0
    text = raw.replace("\r\n", "\n")
    if OLD not in text:
        raise SystemExit("the file does not contain what was expected")
    text = text.replace(OLD, NEW, 1)
    # The file is CRLF, and it stays CRLF.
    TARGET.write_bytes(text.replace("\n", "\r\n").encode("utf-8"))
    print("rules 135 to 137 are in AGENTS.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
