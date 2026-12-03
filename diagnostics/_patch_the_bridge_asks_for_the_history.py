"""Three more things the bridge must do.

1. **One more wrapper.**  A file can arrive inside `associatedChildMessage`
   as well -- that is the shape an album's pictures arrive in -- and the
   file inside it is still the file.

2. **A file the student sent themselves is not kept.**  The bridge reads
   what the university told the student.  The student's own pictures are
   none of the assistant's business, and on a machine whose disk is
   nearly full, nine megabytes of somebody's holiday photos is a real
   cost for nothing.  The message is still written down; only the file
   is left alone.

3. **The whole history can be asked for without a new scan.**  WhatsApp
   pushes a phone's history to a device that has just paired, so the
   only way to get the history again used to be to pair again -- and
   pairing again means the student scanning a code.  The library can
   also ask the server for the whole of the message collection, which is
   the same history without the student doing anything.  It is put
   behind a door of its own on the loopback interface, with the token.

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

    # -- 1. one more wrapper ---------------------------------------------
    text = splice(
        text,
        """  "lottieStickerMessage",
  "groupMentionedMessage",
];""",
        """  "lottieStickerMessage",
  "groupMentionedMessage",
  "associatedChildMessage",
  "statusMentionMessage",
  "groupStatusMentionMessage",
  "pollCreationOptionImageMessage",
];""",
        "the album's wrapper",
    )

    # -- 2. a file the student sent themselves is not kept ---------------
    text = splice(
        text,
        """        if (media) {
          if (media.caption) entry.caption = media.caption;
          const kept = await downloadMedia(sock, message, media);
          if (kept) {
            entry.media = kept.path;
            entry.media_name = kept.name;
            entry.media_type = kept.media_type;
            entry.media_size = kept.size;
          }
        }""",
        """        if (media) {
          if (media.caption) entry.caption = media.caption;
          // A file the student sent themselves is not kept.  The
          // assistant is here to read what the university told the
          // student; the student's own pictures are not that, and on a
          // machine whose disk is nearly full a holiday video is a real
          // cost for nothing.  The message itself is still written down.
          if (message.key && message.key.fromMe) {
            console.log(
              `[${new Date().toISOString()}] a file the student sent ` +
                "themselves is not kept: " +
                (media.fileName || media.mimetype || "a file")
            );
          } else {
            const kept = await downloadMedia(sock, message, media);
            if (kept) {
              entry.media = kept.path;
              entry.media_name = kept.name;
              entry.media_type = kept.media_type;
              entry.media_size = kept.size;
            }
          }
        }""",
        "a file the student sent themselves",
    )

    # -- 3. the whole history, without a new scan ------------------------
    text = splice(
        text,
        """    if (url.pathname === "/logout") {""",
        """    if (url.pathname === "/pull-history") {
      // The whole history of the phone, asked for from the server.
      //
      // WhatsApp pushes a phone's history to a device that has just
      // paired, which is why the history used to mean pairing again --
      // and pairing again means the student scanning a code.  The
      // library can ask the server for the whole of the message
      // collection as well, which is the same history and costs the
      // student nothing.
      try {
        const pulled = await withTimeout(
          sock.resyncAppState(["critical_block"], true),
          60000
        );
        response.writeHead(200, { "Content-Type": "application/json" });
        response.end(
          JSON.stringify({
            status: "pulling",
            note: "The phone is being asked for its whole history again.",
            detail: pulled === undefined ? "" : "asked",
          })
        );
        return;
      } catch (error) {
        response.writeHead(502, { "Content-Type": "application/json" });
        response.end(
          JSON.stringify({
            error:
              "the history could not be asked for: " +
              (error && error.message ? error.message : error),
          })
        );
        return;
      }
    }

    if (url.pathname === "/logout") {""",
        "the door that asks for the history",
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
