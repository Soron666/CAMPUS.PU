"""A deleted chat must not come back in the browser either.

The service already refuses to write a chat back that was deleted while
its answer was on its way.  The browser did not: when the late answer
arrived, ``touchConversation`` put the chat into the list again, under a
**new** id (because deleting the open chat starts a new one), so the
student was shown a chat they had just deleted -- and the service had
never heard of it.

The turn now remembers the chat it belongs to, and the chats that have
been deleted are remembered, so a late answer does not put one back.

``app.js`` is CRLF, so it is patched with the bytes.
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP_JS = ROOT / "campus_pu" / "api" / "web" / "app.js"


def splice(data: bytes, old: str, new: str) -> bytes:
    old_b = old.replace("\n", "\r\n").encode("utf-8")
    new_b = new.replace("\n", "\r\n").encode("utf-8")
    found = data.count(old_b)
    if found != 1:
        raise SystemExit(
            "the piece to replace was found %d times in %s, so nothing was changed"
            % (found, old.splitlines()[0] if old else "")
        )
    return data.replace(old_b, new_b)


def main() -> None:
    data = APP_JS.read_bytes()

    # 1. The state remembers the chats that were deleted.
    data = splice(
        data,
        """    abortSession: "",       // the chat that answer belongs to
""",
        """    abortSession: "",       // the chat that answer belongs to
    deleted: {},            // the chats that were deleted, by id
""",
    )

    # 2. The turn remembers the chat it belongs to.
    data = splice(
        data,
        """    state.personalNotes = [];
    state.busy = true;
    el.send.disabled = true;
    showStatus("thinking…");
""",
        """    state.personalNotes = [];
    // The chat this turn belongs to.  The answer can arrive after the
    // student has deleted that chat, and then it must not put the chat
    // back into the list.
    var turnSession = state.sessionId;
    state.busy = true;
    el.send.disabled = true;
    showStatus("thinking…");
""",
    )

    # 3. The late answer does not add the chat back.
    data = splice(
        data,
        """      touchConversation(question);
      // The chips are the student's, and what they have in front of them
""",
        """      // **A chat that was deleted while its answer was on its way is
      // not put back.**  The service was asked to forget the chat and
      // will not write it back -- but the browser would have added it
      // again here, under a new id, so a chat the student had just
      // deleted would reappear in the sidebar with the question still
      // on it, and the service had never heard of it.  The turn knows
      // which chat it belongs to, and a chat that has been deleted is
      // not added.
      if (!state.deleted[turnSession]) {
        touchConversation(question);
      }
      // The chips are the student's, and what they have in front of them
""",
    )

    # 4. The delete is remembered.
    data = splice(
        data,
        """    state.conversations = state.conversations.filter(function (c) { return c.id !== id; });
    try {
      var mine = JSON.parse(localStorage.getItem("campuspu.conversations") || "[]");
""",
        """    // The chat is remembered as deleted, so that an answer that was
    // already on its way does not put it back into the list when it
    // arrives.
    state.deleted[id] = true;
    state.conversations = state.conversations.filter(function (c) { return c.id !== id; });
    try {
      var mine = JSON.parse(localStorage.getItem("campuspu.conversations") || "[]");
""",
    )

    # 5. "Delete all" remembers them all.
    data = splice(
        data,
        """      .then(function () {
        state.conversations = [];
        saveConversations();
        newChat();
      })
""",
        """      .then(function () {
        ids.forEach(function (id) { state.deleted[id] = true; });
        state.conversations = [];
        saveConversations();
        newChat();
      })
""",
    )

    APP_JS.write_bytes(data)
    print("app.js patched")


if __name__ == "__main__":
    main()
