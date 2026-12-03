"""Ask the phone for the messages the server still holds.

WhatsApp tells a device that has just come back online how many
messages it has not seen -- the "offline preview" -- and the device asks
for them with an `offline_batch`.  The library does that by itself when
the server sends the preview, and it did: the bridge fetched 117
messages at 07:51 on the third of December, and the teacher's marks
sheet was one of them.  Its file was never kept, because the download
call was broken then.

So the question is not *how to download* the file -- that is fixed -- it
is **how to ask for the message again**.  The server holds it; the
device has already taken delivery of it once.

The bridge can ask for itself, the way the library does when the server
sends the preview: the same `ib` node with the same `offline_batch`
inside it.  It is the same request, sent on purpose instead of in
answer to a preview that may not come.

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

    text = splice(
        text,
        """      try {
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
      } catch (error) {""",
        """      try {
        // The messages the server still holds for this device.
        //
        // WhatsApp tells a device that has just come back online how
        // many messages it has not seen, and the device asks for them
        // with an `offline_batch` inside an `ib` node.  The library
        // sends that by itself when the server sends the preview -- and
        // the preview does not always come.  The same request is sent
        // here on purpose.
        await withTimeout(
          sock.sendNode({
            tag: "ib",
            attrs: {},
            content: [{ tag: "offline_batch", attrs: { count: "100" } }],
          }),
          30000
        );
        console.log(
          `[${new Date().toISOString()}] the phone was asked for the ` +
            "messages the server still holds"
        );
        // And the whole of the message collection, which is the other
        // way the server hands a device its history.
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
      } catch (error) {""",
        "the request for the messages the server holds",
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
