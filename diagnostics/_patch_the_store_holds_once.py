"""Remove the second copy of ``holds()`` from the conversation store.

The patch script that added the rule was run twice, and the second run
wrote the method a second time -- the file had it defined twice, with
one blank line between the copies.  One copy is enough; the second one
was dead weight that only confused anybody reading the file.

This is the store half of ``_patch_the_deleted_chat_stays_deleted.py``,
run on its own so that the browser half, which was already applied, is
not looked for again.
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONVERSATION_PY = ROOT / "campus_pu" / "conversation.py"

METHOD = '''    def holds(self, session_id: str, conversation: Conversation) -> bool:
        """Is this conversation still the one under this key?

        A chat that was deleted while its answer was being written is
        not written back.  The student asked for it to go, and the
        answer that was on its way put it in the list again -- so the
        answer is looked up, and the conversation that is under the key
        is compared with the one the turn belongs to.
        """

        key = (session_id or "").strip() or "default"
        return self._sessions.get(key) is conversation
'''


def main() -> None:
    data = CONVERSATION_PY.read_bytes()
    body = METHOD.encode("utf-8")
    found = data.count(body)

    if found == 2:
        # The two copies are separated by one blank line, so that is
        # what comes between them.
        data = data.replace(body + b"\n" + body, body)
    elif found != 1:
        raise SystemExit("the method holds() was found %d times" % found)

    CONVERSATION_PY.write_bytes(data)
    print("conversation.py: %d copy of holds() left" % data.count(body))


if __name__ == "__main__":
    main()
