"""Take the files the phone's history carries.

The library hands the phone's history over as `messaging-history.set`,
not as `messages.upsert` -- so the bridge never saw it, and a file that
a teacher posted while the bridge was down never came down either.  The
marks sheet of the third of December was one of those.

A message from the history often does not say **who** sent it: the
history blob carries no push name.  A message that does not say who sent
it is not written down as a message, because it would take the place of
a message that does say -- and the record keeps a limited number of
them.  Its **file** is still taken.  That is the thing the history is
for.

The file is LF.
"""

from __future__ import annotations

import sys
from pathlib import Path

BRIDGE = Path(__file__).resolve().parent.parent / "campus_pu" / "whatsapp_bridge" / "bridge.js"


def splice(text: str, old: str, new: str, what: str) -> str:
    """Replace one block of the file, once, and say if it was already there."""

    if new in text:
        print(f"  {what}: already done")
        return text
    if old not in text:
        raise SystemExit(f"  {what}: the block to replace was not found")
    print(f"  {what}: patched")
    return text.replace(old, new, 1)


def main() -> int:
    original = BRIDGE.read_text(encoding="utf-8")
    text = original

    # -- 1. the per-message work, in one place --------------------------
    text = splice(
        text,
        """    sock.ev.on("messages.upsert", async ({ messages, type }) => {
      for (const message of messages) {
        const text = messageText(message);""",
        """    /**
     * One message, taken from the phone.
     *
     * A message from the **live** feed and a message from the phone's
     * **history** are read the same way.  The difference is that a
     * message from the history often does not say **who** sent it --
     * the history blob carries no push name -- and a message that does
     * not say who sent it is not written down as a message: it would
     * take the place of a message that does say, and the record keeps a
     * limited number of them.  Its **file** is still taken.  That is
     * the thing the history is for.
     */
    async function takeMessage(sock, message, kind, options) {
      const settings = options || {};
      {
        const text = messageText(message);""",
        "the work of taking a message",
    )

    text = splice(
        text,
        """          kind: type === "notify" || type === "append" ? "history" : "live",
        };""",
        """          kind: kind,
        };""",
        "where the message came from",
    )

    text = splice(
        text,
        """        writeMessage(entry);
      }
      writeStatus();
    });""",
        """        if (settings.write === false) return;
        writeMessage(entry);
      }
    }

    sock.ev.on("messages.upsert", async ({ messages, type }) => {
      const kind = type === "notify" || type === "append" ? "history" : "live";
      for (const message of messages) {
        await takeMessage(sock, message, kind);
      }
      writeStatus();
    });

    /**
     * The phone's history.
     *
     * The library hands it over as its own event, with the messages of
     * every conversation the phone holds.  The bridge did not listen
     * for it, so the files that came with those messages were never
     * fetched -- and a file that was never fetched is a file the
     * assistant does not have.
     */
    sock.ev.on("messaging-history.set", async (data) => {
      const messages = (data && data.messages) || [];
      if (!messages.length) return;
      let files = 0;
      for (const message of messages) {
        const who = senderName(message);
        const before = mediaDownloaded;
        await takeMessage(sock, message, "history", { write: Boolean(who) });
        if (mediaDownloaded > before) files += 1;
      }
      console.log(
        `[${new Date().toISOString()}] the history brought ${messages.length} ` +
          `message(s) and ${files} file(s)`
      );
      writeStatus();
    });""",
        "the phone's history",
    )

    text = splice(
        text,
        """          continue;
        }
        const chat = groupId(message);""",
        """          return;
        }
        const chat = groupId(message);""",
        "the unknown shape leaves the function",
    )

    if text == original:
        print("nothing to do")
        return 0

    if "\r\n" in text:
        print("  the file is written with LF line endings")
        text = text.replace("\r\n", "\n")

    BRIDGE.write_text(text, encoding="utf-8", newline="\n")
    print(f"bridge.js written: {BRIDGE}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
