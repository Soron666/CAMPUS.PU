"""Add the last of the rule for a deleted chat that stays deleted.

Rule 198 said that the service does not write a deleted chat back, and
that the browser stops the request that belonged to it.  It did not yet
say that the **browser's own list** of chats is not put back either --
which is the half that was still missing: the late answer called
``touchConversation``, which added the chat to the sidebar again, under
a new id, so a chat the student had just deleted reappeared in front
of them and the service had never heard of it.

The rule is in one place, so it is changed there rather than added to.
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
AGENTS = ROOT / "AGENTS.md"

OLD = """    browser stops the request that belonged to the deleted chat, and
    only that one -- a chat that is merely open must not have its
    answer cut off.  A stopped answer is not reported as "the service
    is not running", because the service is running fine: the student
    asked for the answer to stop.
"""

NEW = """    browser stops the request that belonged to the deleted chat, and
    only that one -- a chat that is merely open must not have its
    answer cut off.  A stopped answer is not reported as "the service
    is not running", because the service is running fine: the student
    asked for the answer to stop.  And the browser's **own** list of
    chats is not put back either: the turn remembers the chat it
    belongs to, and a chat that has been deleted is not added to the
    sidebar when the answer that was on its way finally arrives.
"""


def main() -> None:
    data = AGENTS.read_bytes()
    for eol, name in (("\r\n", "CRLF"), ("\n", "LF")):
        old = OLD.replace("\n", eol).encode("utf-8")
        new = NEW.replace("\n", eol).encode("utf-8")
        if data.count(old) == 1:
            AGENTS.write_bytes(data.replace(old, new))
            print("AGENTS.md patched (%s)" % name)
            return
    raise SystemExit("the rule was not found")


if __name__ == "__main__":
    main()
