"""Write the rule for a deleted chat that stays deleted.

The rules live in ``AGENTS.md`` as numbered rules, and each round adds
one.  The file is CRLF, so it is patched with the bytes and the line
ending is put back the way it was found.
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
AGENTS = ROOT / "AGENTS.md"

OLD = """    student's own material loosens it for the whole corpus, so it is a
    decision about the gate, and it is not made quietly.
## Things that are known to be awkward
"""

NEW = """    student's own material loosens it for the whole corpus, so it is a
    decision about the gate, and it is not made quietly.
198. **A deleted chat stays deleted.** The delete used to take the
    entry off the sidebar first, fire two requests and swallow any
    failure -- so a refused delete brought the chat back on the next
    refresh, and nothing was said about it.  Now the server is asked
    **first**, and the entry goes when the server says so; and there is
    **one** endpoint, `DELETE /chat/history`, because it is the one
    that forgets the conversation in the service's memory *and* in the
    student's account, and it works for a signed-out student too,
    whose chat lives in the browser.  A refusal is said: "The chat
    could not be deleted: ...".  A chat made while signed out lives in
    the browser's own list, so that list is cleaned as well -- otherwise
    signing out brought the ghost chat back, and the service had never
    heard of it.  And an answer that was **already on its way** does
    not put the chat back: the service asks, before it writes a chat
    back, whether that chat is still the one under the key; and the
    browser stops the request that belonged to the deleted chat, and
    only that one -- a chat that is merely open must not have its
    answer cut off.  A stopped answer is not reported as "the service
    is not running", because the service is running fine: the student
    asked for the answer to stop.
## Things that are known to be awkward
"""


def main() -> None:
    data = AGENTS.read_bytes()
    for eol, name in ((b"\r\n", "CRLF"), (b"\n", "LF")):
        old = OLD.replace("\n", eol.decode()).encode("utf-8")
        new = NEW.replace("\n", eol.decode()).encode("utf-8")
        if data.count(old) == 1:
            AGENTS.write_bytes(data.replace(old, new))
            print("AGENTS.md patched (%s)" % name)
            return
    raise SystemExit("the place for the rule was not found")


if __name__ == "__main__":
    main()
