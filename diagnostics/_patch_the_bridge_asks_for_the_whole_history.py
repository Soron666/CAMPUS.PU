"""Ask Baileys for the whole history, not only the recent part.

The library's default configuration **refuses** the `FULL` history sync:

    shouldSyncHistoryMessage: ({ syncType }) => {
        return syncType !== proto.HistorySync.HistorySyncType.FULL;
    },

The server sends the `FULL` sync when a phone pairs -- it is the blob
that carries the phone's whole history, in three chunks.  Baileys threw
it away, every time, and the assistant saw only the recent messages.
That is why the groups had their last day's talk and never their past,
and why the marks sheet a teacher posted on the third of December never
came down: the message had been delivered once, and the file had been
thrown away with the history that carried it.

The bridge now asks for the `FULL` sync by name.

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
        """      syncFullHistory: true,
    });""",
        """      syncFullHistory: true,
      // **The whole history, not only the recent part.**
      //
      // The library's own default refuses the `FULL` history sync --
      // the one that carries the phone's whole history -- and processes
      // the rest.  So the groups had their recent messages and never
      // their past, and a file that was posted in a group was thrown
      // away with the history that carried it.
      //
      // The `FULL` sync is what the assistant is here for, so it is
      // asked for by name.
      shouldSyncHistoryMessage: () => true,
    });""",
        "the whole history",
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
