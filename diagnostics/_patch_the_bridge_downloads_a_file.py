"""Baileys 7 moved the media download out of the socket.

The bridge asked the socket for the file of a message:

    sock.downloadMediaMessage(message, "buffer", {})

and the socket has no such method in Baileys 7 -- so every file was
refused with "sock.downloadMediaMessage is not a function", and the
folder the files arrive in stayed empty.  The teacher's marks sheet --
the PDF that was shared in the CSE403 group -- never came down, and a
question about it was answered from the group's chatter instead of
from the file.

In Baileys 7 the download is a function of the library:

    downloadContentFromMessage({mediaKey, directPath, url}, kind, opts)

and it answers with a stream, which `toBuffer` collects.  The kind is
the one the reader already knows: "document", "image", "video", "audio" --
and those are the names the library's own key table uses, so a document
is decrypted with the document key and a picture with the image key.

The file's own name and type are unchanged, so the Python side reads
the file exactly as it read the files that did arrive.

Usage:
    python diagnostics/_patch_the_bridge_downloads_a_file.py
"""

from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
BRIDGE = ROOT / "campus_pu" / "whatsapp_bridge" / "bridge.js"

NL = "\r\n"
#: The bridge is written with LF endings.
NL_LF = "\n"


def lines(*parts: str) -> str:
    """The parts as one block, with the file's own endings."""

    return NL.join(parts)


IMPORT_OLD = lines(
    "import makeWASocket, {",
    "  useMultiFileAuthState,",
    "  DisconnectReason,",
    '} from "@whiskeysockets/baileys";',
)

IMPORT_NEW = lines(
    "import makeWASocket, {",
    "  useMultiFileAuthState,",
    "  DisconnectReason,",
    "  downloadContentFromMessage,",
    "  getUrlFromDirectPath,",
    "  toBuffer,",
    '} from "@whiskeysockets/baileys";',
)

DOWNLOAD_OLD = lines(
    "  try {",
    "    fs.mkdirSync(MEDIA_DIR, { recursive: true });",
    "    const buffer = await withTimeout(",
    '      sock.downloadMediaMessage(message, "buffer", {}),',
    "      30000",
    "    );",
    "    if (!buffer || !buffer.length) return null;",
)

DOWNLOAD_NEW = lines(
    "  try {",
    "    fs.mkdirSync(MEDIA_DIR, { recursive: true });",
    "    // Baileys 7 has no `sock.downloadMediaMessage`: the download is a",
    "    // function of the library, and it answers with a stream.  The kind",
    "    // is the one the reader already knows -- document, image, video,",
    "    // audio -- and those are the names the library's own key table",
    "    // uses, so the file is decrypted with the key of its own kind.",
    "    const raw = rawMediaOf(message);",
    "    if (!raw) return null;",
    "    const downloadUrl = raw.directPath",
    "      ? getUrlFromDirectPath(raw.directPath)",
    "      : undefined;",
    "    const stream = await withTimeout(",
    "      downloadContentFromMessage(",
    "        {",
    "          mediaKey: raw.mediaKey,",
    "          directPath: raw.directPath,",
    "          url: downloadUrl,",
    "        },",
    "        media.kind",
    "      ),",
    "      30000",
    "    );",
    "    const buffer = await toBuffer(stream);",
    "    if (!buffer || !buffer.length) return null;",
)

RAW_OLD = lines(
    "function mediaOf(message) {",
)

RAW_NEW = lines(
    "/**",
    " * The attachment of a message, as the library wrote it.",
    " *",
    " * The keys of the file live here and not in `mediaOf`, because they",
    " * are bytes and cannot be written down with the message.",
    " */",
    "function rawMediaOf(message) {",
    "  const body = (message && message.message) || {};",
    "  const kinds = [",
    '    "documentMessage",',
    '    "imageMessage",',
    '    "videoMessage",',
    '    "audioMessage",',
    '    "stickerMessage",',
    "  ];",
    "  for (const kind of kinds) {",
    "    const media = body[kind];",
    '    if (media && typeof media === "object") return media;',
    "  }",
    "  return null;",
    "}",
    "",
    "function mediaOf(message) {",
)


def splice(text: str, old: str, new: str, label: str) -> str:
    """Replace one block, or refuse the whole file."""

    if old not in text:
        raise SystemExit(f"the {label} is not in the file -- nothing was written")
    return text.replace(old, new, 1)


def main() -> int:
    source = BRIDGE.read_text(encoding="utf-8", newline="")

    if "downloadContentFromMessage" in source:
        print("the bridge already downloads a file")
        return 0

    patched = splice(source, IMPORT_OLD.replace(NL, NL_LF), IMPORT_NEW, "the import of the library")
    patched = splice(patched, DOWNLOAD_OLD.replace(NL, NL_LF), DOWNLOAD_NEW, "the download")
    patched = splice(patched, RAW_OLD.replace(NL, NL_LF), RAW_NEW, "the raw attachment")

    BRIDGE.write_text(patched, encoding="utf-8", newline="")
    print("patched", BRIDGE)
    return 0


if __name__ == "__main__":
    sys.exit(main())
