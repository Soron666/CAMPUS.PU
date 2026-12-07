"""Make a deleted chat stay deleted -- the second half of the fix.

The first patch put the rule in: the server does not write a chat back
that was deleted while its answer was on the way, and the browser asks
the server first, waits for the answer, says so when the server says no,
and cleans its own copy of the chat.

This patch closes the holes that were left:

  * the rule was written twice in ``conversation.py`` (the patch script
    had been run twice, and the second copy had the same text), so the
    file had the method defined twice;
  * the browser did not say *which* chat the answer on its way belonged
    to, so deleting an old chat could stop the answer of the chat the
    student was in;
  * a stopped answer was reported as "The service is not running", which
    is not true -- the service is running fine, the student asked for
    the answer to stop;
  * the request that could be stopped was not forgotten when the turn
    was over.

The files are patched with the bytes, so the line endings each file
already has are kept: ``app.js`` is CRLF and ``conversation.py`` is LF.
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP_JS = ROOT / "campus_pu" / "api" / "web" / "app.js"
CONVERSATION_PY = ROOT / "campus_pu" / "conversation.py"


def splice(data: bytes, old: str, new: str, eol: str) -> bytes:
    """Replace one piece of a file, keeping its line endings.

    ``old`` and ``new`` are written with newlines; they are turned into
    the file's own line ending before they are looked for, so a patch
    never turns a CRLF file into an LF one.
    """

    old_b = old.replace("\n", eol).encode("utf-8")
    new_b = new.replace("\n", eol).encode("utf-8")
    found = data.count(old_b)
    if found != 1:
        raise SystemExit(
            "the piece to replace was found %d times in %s, so nothing was changed"
            % (found, old.splitlines()[0] if old else "")
        )
    return data.replace(old_b, new_b)


# ── the browser ──────────────────────────────────────────────────

def patch_app_js() -> None:
    data = APP_JS.read_bytes()

    # 1. The state says which chat the answer on its way belongs to.
    data = splice(
        data,
        """    abort: null,            // stops the answer that is on its way
""",
        """    abort: null,            // stops the answer that is on its way
    abortSession: "",       // the chat that answer belongs to
""",
        "\r\n",
    )

    # 2. The request that can be stopped says which chat it is for.
    data = splice(
        data,
        """    var controller = new AbortController();
    state.abort = controller;
""",
        """    var controller = new AbortController();
    state.abort = controller;
    // Which chat the answer on its way belongs to.  The student can
    // open another chat while this one is still being written, and the
    // answer must only be stopped for the chat it belongs to.
    state.abortSession = state.sessionId;
""",
        "\r\n",
    )

    # 3. Only the answer of the deleted chat is stopped.
    data = splice(
        data,
        """        if (id === state.sessionId && state.abort) {
          try { state.abort.abort(); } catch (e) { /* the stream is already over */ }
          state.abort = null;
        }
""",
        """        if (state.abort && state.abortSession === id) {
          try { state.abort.abort(); } catch (e) { /* the stream is already over */ }
          state.abort = null;
          state.abortSession = "";
        }
""",
        "\r\n",
    )

    # 4. "Delete all" stops the answer that is on its way too.
    data = splice(
        data,
        """    var ids = state.conversations.map(function (c) { return c.id; });
    Promise.all(ids.map(function (id) { return forgetOnServer(id); }))
""",
        """    var ids = state.conversations.map(function (c) { return c.id; });
    // An answer that is still on its way belongs to a chat that is
    // going: it is stopped, so it is not written back over the list
    // that is about to be emptied.
    if (state.abort) {
      try { state.abort.abort(); } catch (e) { /* the stream is already over */ }
      state.abort = null;
      state.abortSession = "";
    }
    Promise.all(ids.map(function (id) { return forgetOnServer(id); }))
""",
        "\r\n",
    )

    # 5. A stopped answer is not a service that is not running.
    data = splice(
        data,
        """    }).catch(function (error) {
      // The service is not answering.  Say what to do about it, because
""",
        """    }).catch(function (error) {
      // **The answer was stopped on purpose.**  The student deleted the
      // chat while it was being written, so there is nothing to say
      // about a service that is not running: the service is running
      // fine, the answer was called off.  The half-written answer goes,
      // and the chat stays gone.
      if (error && error.name === "AbortError") {
        if (body.parentNode) { body.parentNode.removeChild(body.parentNode); }
        bot.tag.textContent = "stopped";
        pupa.setState("idle");
        return;
      }
      // The service is not answering.  Say what to do about it, because
""",
        "\r\n",
    )

    # 6. The request that could be stopped is forgotten when the turn ends.
    #    The line before it is in the pattern, because the same three
    #    lines are at the end of the command runner as well.
    data = splice(
        data,
        """      pupa.say("The service is not running, so I had nothing to read.", 5000);
    }).then(function () {
      state.busy = false;
      el.send.disabled = !el.input.value.trim();
      restoreMode();
    });
""",
        """      pupa.say("The service is not running, so I had nothing to read.", 5000);
    }).then(function () {
      state.busy = false;
      state.abort = null;
      state.abortSession = "";
      el.send.disabled = !el.input.value.trim();
      restoreMode();
    });
""",
        "\r\n",
    )

    APP_JS.write_bytes(data)
    print("app.js patched")


# ── the store ────────────────────────────────────────────────────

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


def patch_conversation_py() -> None:
    data = CONVERSATION_PY.read_bytes()
    body = METHOD.encode("utf-8")

    found = data.count(body)
    if found == 2:
        # The patch script had been run twice, so the method was in the
        # file twice.  One copy is enough; the second one was dead
        # weight that only confused anybody reading the file.  The two
        # copies are separated by one blank line, so that is what comes
        # between them.
        data = data.replace(body + b"\n" + body, body)
    elif found == 1:
        pass
    else:
        raise SystemExit("the method holds() was found %d times" % found)

    CONVERSATION_PY.write_bytes(data)
    print("conversation.py patched (%d copies left)" % data.count(body))


if __name__ == "__main__":
    patch_app_js()
    patch_conversation_py()
