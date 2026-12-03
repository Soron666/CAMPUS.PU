"""Make the bridge see the file a message carries, and know what it is.

Two faults, both of them invisible from the outside:

1. **A file inside a wrapper was not seen at all.**  A document with a
   caption, a message that disappears, an edited message: the file is one
   layer down, inside a wrapper that carries nothing else.  The bridge
   looked at the top layer only, so such a message arrived with no words
   and no file -- and was dropped before anything was written down.  The
   marks sheet the teacher posted was one of those.

2. **A file without a name of its own was written without a type.**  The
   extension was asked of the mime type with the function that asks a file
   name, and "application/pdf" has no dot in it -- so every unnamed file
   was written with no extension at all, and the reader, which works out
   what a file is from its extension, could not tell a PDF from a
   photograph.

The patch is one file, written once, and the file is left with the line
endings it is written in (LF).
"""

from __future__ import annotations

import sys
from pathlib import Path

BRIDGE = Path(__file__).resolve().parent.parent / "campus_pu" / "whatsapp_bridge" / "bridge.js"

MARKER = "const WRAPPED_BODIES = ["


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

    # -- 1. the body of a message, with the wrappers taken off -----------
    text = splice(
        text,
        """/** The text of a message, whatever shape it arrived in. */
function messageText(message) {
  const body = message.message || {};""",
        """/**
 * The body of a message, with the wrappers taken off.
 *
 * A file does not always arrive on its own.  A document with a caption, a
 * message that disappears, an edited message: the file is one layer down,
 * inside a wrapper that carries nothing else.  The bridge used to look at
 * the top layer only, so a file that arrived in one of those shapes was
 * not seen at all -- and a marks sheet posted as a document with a caption
 * was one of them.
 */
const WRAPPED_BODIES = [
  "documentWithCaptionMessage",
  "viewOnceMessage",
  "viewOnceMessageV2",
  "viewOnceMessageV2Extension",
  "ephemeralMessage",
  "editedMessage",
  "botInvokeMessage",
  "lottieStickerMessage",
  "groupMentionedMessage",
];

function bodyOf(message) {
  let body = (message && message.message) || {};
  for (const name of WRAPPED_BODIES) {
    const inner = body[name];
    if (inner && typeof inner === "object" && inner.message) {
      body = inner.message;
      break;
    }
  }
  return body;
}

/** The text of a message, whatever shape it arrived in. */
function messageText(message) {
  const body = bodyOf(message);""",
        "the body of a message",
    )

    # -- 2. the file a message carries, and its kind ---------------------
    text = splice(
        text,
        """function rawMediaOf(message) {
  const body = (message && message.message) || {};
  const kinds = [
    "documentMessage",
    "imageMessage",
    "videoMessage",
    "audioMessage",
    "stickerMessage",
  ];
  for (const kind of kinds) {
    const media = body[kind];
    if (media && typeof media === "object") return media;
  }
  return null;
}""",
        """function rawMediaOf(message) {
  const body = bodyOf(message);
  const kinds = [
    ["documentMessage", "document"],
    ["imageMessage", "image"],
    ["videoMessage", "video"],
    ["audioMessage", "audio"],
    ["stickerMessage", "image"],
  ];
  for (const pair of kinds) {
    const media = body[pair[0]];
    if (media && typeof media === "object") {
      return { field: pair[0], kind: pair[1], media: media };
    }
  }
  return null;
}""",
        "the file a message carries",
    )

    text = splice(
        text,
        """function mediaOf(message) {
  const body = (message && message.message) || {};
  const kinds = [
    ["documentMessage", "document"],
    ["imageMessage", "image"],
    ["videoMessage", "video"],
    ["audioMessage", "audio"],
    ["stickerMessage", "image"],
  ];
  for (const pair of kinds) {
    const media = body[pair[0]];
    if (media && typeof media === "object") {
      return {
        kind: pair[1],
        mimetype: String(media.mimetype || ""),
        fileName: String(media.fileName || ""),
        caption: String(media.caption || ""),
        length: Number(media.fileLength || 0),
      };
    }
  }
  return null;
}""",
        """function mediaOf(message) {
  const raw = rawMediaOf(message);
  if (!raw) return null;
  const media = raw.media;
  return {
    kind: raw.kind,
    mimetype: String(media.mimetype || ""),
    // A document carries its name twice: once as the name it was sent
    // with and once as its title.  The name is the one the student
    // recognises, so that is the one that is kept.
    fileName: String(media.fileName || media.title || ""),
    caption: String(media.caption || ""),
    length: Number(media.fileLength || 0),
  };
}""",
        "what the file is",
    )

    # -- 3. the name of a file -------------------------------------------
    text = splice(
        text,
        """/**
 * A file name that is safe to put in a directory.
 *
 * The name comes from a group chat, which means it can hold a path, a
 * drive letter, a colon or a name the operating system will not accept.
 * The odd characters go, the extension stays -- the extension is what
 * says what the file is -- and the message id is added so that two
 * files of the same name do not overwrite each other.
 */
function safeFileName(name, mimetype, message) {
  let raw = String(name || "").trim();
  if (!raw) raw = "file";
  const suffix = path.extname(raw).toLowerCase();
  let stem = path.basename(raw, path.extname(raw));
  stem = stem.replace(/[^A-Za-z0-9._-]+/g, "_").replace(/^[._-]+|[._-]+$/g, "");
  stem = stem.slice(0, 80) || "file";
  let extension = suffix;
  if (!extension) {
    const guessed = path.extname(String(mimetype || "").split(";")[0]);
    extension = guessed ? guessed.toLowerCase() : "";
  }
  const id =
    message && message.key && message.key.id
      ? String(message.key.id).replace(/[^A-Za-z0-9]/g, "").slice(-12)
      : Date.now().toString(36);
  return `${stem}_${id}${extension}`;
}""",
        """/**
 * The extensions the assistant knows how to read.
 */
const KNOWN_EXTENSIONS = new Set([
  ".pdf", ".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".tif", ".tiff",
  ".xlsx", ".xlsm", ".xls", ".csv", ".docx", ".doc", ".txt", ".md", ".markdown",
  ".rtf", ".mp4", ".3gp", ".ogg", ".opus", ".mp3", ".m4a", ".aac", ".amr",
]);

/**
 * The extension a mime type stands for.
 *
 * A mime type is not a file name: "application/pdf" has no dot in it and
 * no extension at all, so the extension has to be looked up.  The bridge
 * used to ask the mime type for its extension with the function it asks a
 * file name with, and that always answered "no extension" -- so every
 * file that arrived without a name of its own was written with no
 * extension, and the reader could not tell a PDF from a photograph.
 */
const MIME_EXTENSIONS = {
  "application/pdf": ".pdf",
  "application/msword": ".doc",
  "application/vnd.openxmlformats-officedocument.wordprocessingml.document": ".docx",
  "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": ".xlsx",
  "application/vnd.ms-excel": ".xls",
  "text/csv": ".csv",
  "text/plain": ".txt",
  "image/jpeg": ".jpg",
  "image/png": ".png",
  "image/webp": ".webp",
  "image/gif": ".gif",
  "image/bmp": ".bmp",
  "video/mp4": ".mp4",
  "video/3gpp": ".3gp",
  "audio/ogg": ".ogg",
  "audio/opus": ".opus",
  "audio/mpeg": ".mp3",
  "audio/mp4": ".m4a",
  "audio/aac": ".aac",
  "audio/amr": ".amr",
};

function extensionFor(mimetype) {
  const mime = String(mimetype || "").split(";")[0].trim().toLowerCase();
  return MIME_EXTENSIONS[mime] || "";
}

/**
 * The id of a message, which is what a file is known by.
 */
function messageId(message) {
  const key = (message && message.key) || {};
  return String(key.id || "").replace(/[^A-Za-z0-9]/g, "");
}

/**
 * A file name that is safe to put in a directory.
 *
 * The name comes from a group chat, which means it can hold a path, a
 * drive letter, a colon or a character this system will not accept.
 * Those go; the spaces and the dots stay, because the name is what the
 * student recognises when the file is shown back to them.
 *
 * The extension is kept, because the extension is what says what the
 * file is.  When the sender gave no name at all, the message's own id
 * stands in for the name -- and the extension still comes from the type
 * the file arrived as, so a PDF is a PDF on disk.
 */
function safeFileName(name, mimetype, message) {
  const id = messageId(message);
  const raw = String(name || "").trim();
  const suffix = raw ? path.extname(raw).toLowerCase() : "";
  let stem = raw ? path.basename(raw, path.extname(raw)) : "";
  stem = stem.replace(/[\\\\/:*?"<>|\\u0000-\\u001f]+/g, "_").trim();
  stem = stem.replace(/[ .]+$/, "");
  if (!stem) stem = `file_${id.slice(-8)}`;
  stem = stem.slice(0, 80);
  const extension = KNOWN_EXTENSIONS.has(suffix) ? suffix : extensionFor(mimetype);
  const plain = `${stem}${extension}`;
  if (!MEDIA_DIR) return plain;
  // Two files of the same name do not overwrite each other: the second
  // one keeps its own name, with the message's id at the end of it.
  const target = path.join(MEDIA_DIR, plain);
  if (!fs.existsSync(target)) return plain;
  if (id && downloadedFiles.has(id)) return plain;
  return `${stem}_${id.slice(-8)}${extension}`;
}""",
        "the name of a file",
    )

    # -- 4. the files that have been downloaded already -------------------
    text = splice(
        text,
        """const writtenIds = new Set();""",
        """const writtenIds = new Set();

/**
 * The files that have been downloaded already, by the message they came
 * with.
 *
 * The history the phone pushes overlaps itself, and every push would
 * download the same notice again -- a notice is a megabyte and a group
 * sends it to every student in it.  The file that is already on disk is
 * the same file, so it is not fetched a second time.
 */
const downloadedFiles = new Map();""",
        "the files downloaded already",
    )

    text = splice(
        text,
        """        const message = JSON.parse(trimmed);
        if (message && message.id) writtenIds.add(String(message.id));""",
        """        const message = JSON.parse(trimmed);
        if (message && message.id) {
          writtenIds.add(String(message.id));
          if (message.media && message.media_name) {
            downloadedFiles.set(String(message.id), {
              path: String(message.media),
              name: String(message.media_name),
              size: Number(message.media_size || 0),
              media_type: String(message.media_type || ""),
            });
          }
        }""",
        "the files the log already knows",
    )

    # -- 5. the download itself ------------------------------------------
    text = splice(
        text,
        """async function downloadMedia(sock, message, media) {
  if (!MEDIA_DIR || !sock) return null;
  if (mediaDownloaded >= MEDIA_RUN_LIMIT) return null;
  if (media.length && media.length > MEDIA_SIZE_LIMIT) {""",
        """async function downloadMedia(sock, message, media) {
  if (!MEDIA_DIR || !sock) return null;
  if (mediaDownloaded >= MEDIA_RUN_LIMIT) return null;
  // A file that has been downloaded before is not downloaded again.
  const id = messageId(message);
  const known = id ? downloadedFiles.get(id) : null;
  if (known && known.path && fs.existsSync(known.path)) {
    return known;
  }
  if (media.length && media.length > MEDIA_SIZE_LIMIT) {""",
        "a file that is already here",
    )

    text = splice(
        text,
        """    const raw = rawMediaOf(message);
    if (!raw) return null;
    const downloadUrl = raw.directPath
      ? getUrlFromDirectPath(raw.directPath)
      : undefined;
    const stream = await withTimeout(
      downloadContentFromMessage(
        {
          mediaKey: raw.mediaKey,
          directPath: raw.directPath,
          url: downloadUrl,
        },
        media.kind
      ),
      30000
    );
    const buffer = await toBuffer(stream);
    if (!buffer || !buffer.length) return null;
    const name = safeFileName(media.fileName, media.mimetype, message);
    const target = path.join(MEDIA_DIR, name);
    fs.writeFileSync(target, buffer);
    mediaDownloaded += 1;
    console.log(
      `[${new Date().toISOString()}] kept ${name} (${buffer.length} bytes)`
    );
    return {
      path: target,
      name: name,
      size: buffer.length,
      media_type: media.mimetype || "",
    };""",
        """    const raw = rawMediaOf(message);
    if (!raw) return null;
    const file = raw.media;
    const downloadUrl = file.directPath
      ? getUrlFromDirectPath(file.directPath)
      : undefined;
    const stream = await withTimeout(
      downloadContentFromMessage(
        {
          mediaKey: file.mediaKey,
          directPath: file.directPath,
          url: downloadUrl,
        },
        media.kind
      ),
      30000
    );
    const buffer = await toBuffer(stream);
    if (!buffer || !buffer.length) return null;
    const name = safeFileName(media.fileName, media.mimetype, message);
    const target = path.join(MEDIA_DIR, name);
    fs.writeFileSync(target, buffer);
    mediaDownloaded += 1;
    const kept = {
      path: target,
      name: name,
      size: buffer.length,
      media_type: media.mimetype || "",
    };
    if (id) downloadedFiles.set(id, kept);
    console.log(
      `[${new Date().toISOString()}] kept ${name} (${buffer.length} bytes)`
    );
    return kept;""",
        "the download",
    )

    # -- 6. a message that grew is written down again -------------------
    text = splice(
        text,
        """const downloadedFiles = new Map();""",
        """const downloadedFiles = new Map();

/**
 * The ids of the messages that were written down with a file.
 *
 * The history the phone pushes overlaps itself, so a message is written
 * once.  But a message can **grow**: the first time it came it was a
 * line of words, and the next time it came with the file that belongs to
 * it.  The line that is already there does not say so, so the message is
 * written again with the file on it.
 */
const writtenWithMedia = new Set();""",
        "the messages written with a file",
    )

    text = splice(
        text,
        """          if (message.media && message.media_name) {
            downloadedFiles.set(String(message.id), {""",
        """          if (message.media && message.media_name) {
            writtenWithMedia.add(String(message.id));
            downloadedFiles.set(String(message.id), {""",
        "the messages the log already knows with a file",
    )

    text = splice(
        text,
        """  if (message && message.id) {
    if (writtenIds.has(String(message.id))) return;
    writtenIds.add(String(message.id));
  }""",
        """  if (message && message.id) {
    const identifier = String(message.id);
    if (writtenIds.has(identifier)) {
      // A message that is already in the file is not written again --
      // unless it has grown, and a file that has just been downloaded is
      // worth saying: the line that is already there does not say it.
      const carries = Boolean(message.media);
      if (!carries || writtenWithMedia.has(identifier)) return;
    }
    writtenIds.add(identifier);
    if (message.media) writtenWithMedia.add(identifier);
  }""",
        "a message that has grown",
    )

    # -- 7. a message the bridge does not understand is written down -----
    text = splice(
        text,
        """        if (!text && !media) continue;""",
        """        if (!text && !media) {
          // A message with neither words nor a file the bridge knows is
          // a shape it does not understand.  It is written down in the
          // log, because a file that cannot be seen is a file that
          // cannot be downloaded -- and the marks sheet a teacher posted
          // was exactly that.
          const body = (message && message.message) || {};
          console.log(
            `[${new Date().toISOString()}] a message with no words and no ` +
              `file the bridge knows (${Object.keys(body).join(", ") || "nothing"}): ` +
              JSON.stringify(message).slice(0, 1200)
          );
          continue;
        }""",
        "a message the bridge does not understand",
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
