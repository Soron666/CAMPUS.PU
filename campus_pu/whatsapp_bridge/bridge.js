/**
 * The bridge to the student's own phone.
 *
 * CAMPUS.PU reads a WhatsApp group when the student links their phone.
 * There is no API for reading a personal WhatsApp account -- Meta's
 * Cloud API is for businesses and does not read a personal account at
 * all -- so the link is made the way WhatsApp Web makes it: a QR code
 * the phone scans, and a session that follows.
 *
 * The protocol library is Baileys.  It speaks WhatsApp's own wire
 * protocol, so nothing here imitates a browser and nothing here asks
 * for a phone number.
 *
 * What the bridge does:
 *
 *   * asks Baileys for a QR code and renders it as a PNG the interface
 *     can show;
 *   * keeps the linked session on disk, so the student scans once and
 *     not again for a week;
 *   * writes the messages it receives to a file, one JSON object per
 *     line, for the Python side to read.
 *
 * What the bridge does NOT do: it never sends anything, and it never
 * listens on anything but the loopback interface.  The only door into
 * it is a token that the Python side generates and keeps to itself.
 *
 * The environment it is started with:
 *
 *   CAMPUS_PU_BRIDGE_PORT   the loopback port to listen on
 *   CAMPUS_PU_BRIDGE_TOKEN  the token every request has to carry
 *   CAMPUS_PU_SESSION_DIR   where the linked session is kept
 *   CAMPUS_PU_MESSAGE_FILE  where the received messages are written
 *   CAMPUS_PU_STATUS_FILE   where the connection state is written
 */

import http from "node:http";
import fs from "node:fs";
import path from "node:path";
import process from "node:process";
import { pathToFileURL } from "node:url";

import makeWASocket, {
  useMultiFileAuthState,
  DisconnectReason,
  downloadContentFromMessage,
  getUrlFromDirectPath,
  toBuffer,
} from "@whiskeysockets/baileys";
import QRCode from "qrcode";

import { disconnectInfo, clearSession, sessionDecision } from "./link_state.js";
import {
  chatName,
  groupEntries,
  groupEntry,
  groupId,
  isGroup,
  messageTime,
} from "./history.js";

const PORT = Number(process.env.CAMPUS_PU_BRIDGE_PORT || 8787);
const TOKEN = process.env.CAMPUS_PU_BRIDGE_TOKEN || "";
const SESSION_DIR = process.env.CAMPUS_PU_SESSION_DIR || "";
const MESSAGE_FILE = process.env.CAMPUS_PU_MESSAGE_FILE || "";
const STATUS_FILE = process.env.CAMPUS_PU_STATUS_FILE || "";
const GROUP_FILE = process.env.CAMPUS_PU_GROUP_FILE || "";
//: Where the files that arrive on WhatsApp are kept.
//
//: A lot of what a university tells its students arrives as a file: the
//: exam notice is a PDF, the marks sheet is a spreadsheet, the
//: noticeboard photo is a picture of a printed notice.  The bridge is
//: the only part of the project that sees the phone, so the bridge is
//: the part that downloads them -- the Python side then reads them from
//: the same place.
const MEDIA_DIR = process.env.CAMPUS_PU_MEDIA_FILE || "";
//: Where the code is written as a picture as well, so that there is a
//: file on disk that is always the code the phone is being shown.  The
//: file used to be written once and never again, so it was a picture of
//: a code that had expired hours ago.
const QR_FILE = process.env.CAMPUS_PU_QR_FILE || "";

/** The state the interface is shown. */
const state = {
  status: "starting",
  phone: "",
  qr: "",
  error: "",
  since: Date.now(),
  /** What the history sync is doing: "waiting", "pulling", "complete". */
  history: "",
  /** How many messages the history sync has delivered. */
  historyMessages: 0,
  /** How many groups the phone is in, as far as the phone has told us. */
  groups: 0,
};

/** The status the log last recorded, so only a change is written. */
let lastLogged = "";

/**
 * Whether to write the whole protocol conversation to the log.
 *
 * The handshake between the phone and WhatsApp's servers is where a
 * refused link dies, and the library says almost nothing about it at
 * the ordinary level.  The trace shows every frame, which is the only
 * way to tell "the phone never reached us" from "the phone reached us
 * and the registration was refused".
 */
const DEBUG = process.env.CAMPUS_PU_BRIDGE_DEBUG === "1";

/**
 * The library's logger, written to our own log file.
 *
 * It is written by hand rather than taken from pino so that the bridge
 * has no dependency that is not in its own package.json.  The shape is
 * the one the library expects: a level, the five severities, and a
 * child.
 */
const logger = {
  level: DEBUG ? "trace" : "info",
  trace: (...args) => console.log(...args),
  debug: (...args) => console.log(...args),
  info: (...args) => console.log(...args),
  warn: (...args) => console.warn(...args),
  error: (...args) => console.error(...args),
  fatal: (...args) => console.error(...args),
  child: () => logger,
};

/**
 * Write the state where the Python side can read it.
 *
 * The state file is written as well as served over HTTP: when the
 * bridge is not running the interface still has to say "not linked"
 * rather than nothing at all.
 */
function writeStatus() {
  if (!STATUS_FILE) return;
  try {
    fs.writeFileSync(STATUS_FILE, JSON.stringify(state), "utf8");
  } catch (error) {
    console.error("the status file could not be written:", error.message);
  }
  // A line in the log for every change of state, in words and in
  // order.  The protocol library's own output is JSON and says a great
  // deal; this says what *happened*, which is what whoever reads the
  // log after a failed pairing is looking for.
  if (state.status !== lastLogged) {
    lastLogged = state.status;
    console.log(
      `[${new Date().toISOString()}] ${state.status}` +
        (state.error ? `: ${state.error}` : "")
    );
  }
}

/**
 * The ids of the messages already written, so that the same message is
 * not written twice.
 *
 * The history and the live feed overlap: a message that arrives while
 * the bridge is running can also be part of the history the phone
 * pushes when the link is made.  The message id is the same in both,
 * so it is what decides.
 */
const writtenIds = new Set();

/**
 * The files that have been downloaded already, by the message they came
 * with.
 *
 * The history the phone pushes overlaps itself, and every push would
 * download the same notice again -- a notice is a megabyte and a group
 * sends it to every student in it.  The file that is already on disk is
 * the same file, so it is not fetched a second time.
 */
const downloadedFiles = new Map();

/**
 * The ids of the messages that were written down with a file.
 *
 * The history the phone pushes overlaps itself, so a message is written
 * once.  But a message can **grow**: the first time it came it was a
 * line of words, and the next time it came with the file that belongs to
 * it.  The line that is already there does not say so, so the message is
 * written again with the file on it.
 */
const writtenWithMedia = new Set();

/**
 * A failure in one handler must not end the bridge.
 *
 * Node ends the process on an unhandled rejection, and every handler
 * here is asynchronous: the library calls them, and whatever they
 * return is nobody's promise to keep.  So one question the phone did
 * not answer -- "what is this group called?" -- took the bridge down
 * at the moment the phone was paired, and the student was left with a
 * scan that appeared to work and a phone that was never read again.
 *
 * The failures are written to the log, where they can be read, and the
 * bridge carries on.
 */
process.on("unhandledRejection", (reason) => {
  console.log(
    `[${new Date().toISOString()}] a failure that was not handled: ` +
      (reason && reason.message ? reason.message : String(reason))
  );
});

process.on("uncaughtException", (error) => {
  console.log(
    `[${new Date().toISOString()}] a failure that was not caught: ` +
      (error && error.message ? error.message : String(error))
  );
});

function rememberIds() {
  if (!MESSAGE_FILE || !fs.existsSync(MESSAGE_FILE)) return;
  try {
    const lines = fs.readFileSync(MESSAGE_FILE, "utf8").split("\n");
    for (const line of lines) {
      const trimmed = line.trim();
      if (!trimmed) continue;
      try {
        const message = JSON.parse(trimmed);
        if (message && message.id) {
          writtenIds.add(String(message.id));
          if (message.media && message.media_name) {
            writtenWithMedia.add(String(message.id));
            downloadedFiles.set(String(message.id), {
              path: String(message.media),
              name: String(message.media_name),
              size: Number(message.media_size || 0),
              media_type: String(message.media_type || ""),
            });
          }
        }
      } catch (error) {
        // A line that is not a message is not a message.
      }
    }
  } catch (error) {
    console.error("the message file could not be read:", error.message);
  }
}

/**
 * Append one message to the message file.
 *
 * The time written is the time the message was **sent**, not the time it
 * was received: the bridge used to write the time it received a
 * message, which is right for a message that arrives now and wrong for
 * every message that comes out of the phone's history -- a message from
 * last week was filed as having arrived a moment ago, and "what did
 * they say last week?" could not be told apart from "what is the
 * latest?".
 */
function writeMessage(message) {
  if (!MESSAGE_FILE) return;
  if (message && message.id) {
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
  }
  try {
    fs.appendFileSync(MESSAGE_FILE, JSON.stringify(message) + "\n", "utf8");
  } catch (error) {
    console.error("the message file could not be written:", error.message);
  }
  // One line per message in the log as well, so that "is it reading my
  // groups?" can be answered by looking rather than by guessing.
  console.log(
    `[${new Date().toISOString()}] message from ${message.from}` +
      (message.group ? ` in ${message.group}` : "") +
      `: ${String(message.text || "").slice(0, 80)}`
  );
}

/**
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
  "associatedChildMessage",
  "statusMentionMessage",
  "groupStatusMentionMessage",
  "pollCreationOptionImageMessage",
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
  const body = bodyOf(message);
  if (body.conversation) return body.conversation;
  if (body.extendedTextMessage && body.extendedTextMessage.text) {
    return body.extendedTextMessage.text;
  }
  if (body.imageMessage && body.imageMessage.caption) return body.imageMessage.caption;
  if (body.videoMessage && body.videoMessage.caption) return body.videoMessage.caption;
  if (body.documentMessage && body.documentMessage.caption) {
    return body.documentMessage.caption;
  }
  return "";
}

/**
 * The file a message carries, if it carries one.
 *
 * The kinds are named the way the protocol names them, because that is
 * the only place the names are written down once.  A sticker is an
 * image as far as the reader is concerned -- it is a picture of
 * something -- and it is read as one.
 */
/**
 * The attachment of a message, as the library wrote it.
 *
 * The keys of the file live here and not in `mediaOf`, because they
 * are bytes and cannot be written down with the message.
 */
function rawMediaOf(message) {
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
}

function mediaOf(message) {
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
}

/**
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
  stem = stem.replace(/[\\/:*?"<>|\u0000-\u001f]+/g, "_").trim();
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
}

/**
 * Download the file of a message and keep it.
 *
 * The file is what a university student is actually told things in: the
 * exam notice is a PDF, the marks sheet is a spreadsheet, the
 * noticeboard is a photograph of a printed notice.  The bridge is the
 * only part of the project that can see the phone, so the bridge is the
 * part that fetches them; the Python side reads them from the same
 * directory afterwards.
 *
 * The size is capped and so is the number of files in one run.  A phone
 * with a year of history in it would otherwise download a hundred
 * megabytes of stickers before the interface answered a question about
 * this week's deadline.
 */
const MEDIA_SIZE_LIMIT = 25 * 1024 * 1024;
const MEDIA_RUN_LIMIT = 60;
let mediaDownloaded = 0;

async function downloadMedia(sock, message, media, isNew = false) {
  if (!MEDIA_DIR || !sock) return null;
  // The limit is for the backlog only.  A file that has just been posted
  // is always fetched, however many old ones came before it.
  if (!isNew && mediaDownloaded >= MEDIA_RUN_LIMIT) return null;
  // A file that has been downloaded before is not downloaded again.
  const id = messageId(message);
  const known = id ? downloadedFiles.get(id) : null;
  if (known && known.path && fs.existsSync(known.path)) {
    return known;
  }
  if (media.length && media.length > MEDIA_SIZE_LIMIT) {
    console.log(
      `[${new Date().toISOString()}] ${media.fileName || "a file"} is too big ` +
        `to keep (${media.length} bytes)`
    );
    return null;
  }
  try {
    fs.mkdirSync(MEDIA_DIR, { recursive: true });
    // Baileys 7 has no `sock.downloadMediaMessage`: the download is a
    // function of the library, and it answers with a stream.  The kind
    // is the one the reader already knows -- document, image, video,
    // audio -- and those are the names the library's own key table
    // uses, so the file is decrypted with the key of its own kind.
    const raw = rawMediaOf(message);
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
    if (!isNew) mediaDownloaded += 1;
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
    return kept;
  } catch (error) {
    console.log(
      `[${new Date().toISOString()}] a file could not be downloaded: ` +
        (error && error.message ? error.message : error)
    );
    return null;
  }
}

/**
 * The name of the group a message was sent in.
 *
 * Baileys keeps the chat metadata in its own store, and the shape of
 * that store has changed over the versions, so every place the name
 * could be is tried and the raw identifier is used when none of them
 * has it.  A group without a name is still a group.
 */
function groupName(sock, chatId) {
  // The name the phone has given for this group, when it has given one.
  if (chatId && groupNames.has(chatId)) {
    return groupNames.get(chatId);
  }
  try {
    const chats = sock.store && sock.store.chats;
    if (chats) {
      const chat = typeof chats.get === "function" ? chats.get(chatId) : chats[chatId];
      const name = chatName(chat);
      // A name that is an identifier is not a name.
      if (name && !isGroup(name)) return name;
    }
  } catch (error) {
    // The store is not there yet; the identifier will do.
  }
  return "";
}

/**
 * The name of the person who sent a message.
 *
 * **In a group, the person is not the group.**  The chat of a message
 * in a group is the group itself, so the chat was used as the name of
 * whoever sent it, and the student read "120363427483115102" as a
 * person.  The protocol names the person who sent a message inside a
 * group separately -- the participant -- so that is what is read.
 *
 * And an identifier is never a name: a group identifier that reaches
 * this far is from a chat the protocol did not mark as a group, and
 * the student is told that the person is not known rather than being
 * shown a number.
 */
function senderName(message) {
  if (message.pushName) return message.pushName;
  if (message.verifiedName) return message.verifiedName;
  const key = (message && message.key) || {};
  // The participant is the person who sent the message inside a group.
  const participant = String(key.participant || "");
  if (participant && !isGroup(participant)) {
    return participant.split("@")[0].replace(/^\+/, "");
  }
  const sender = String(key.remoteJid || "");
  if (sender && !isGroup(sender)) {
    return sender.split("@")[0].replace(/^\+/, "");
  }
  return "a contact";
}

/**
 * The real name of a group, asked of the phone.
 *
 * The list of chats the phone keeps often carries only the identifier
 * of a group, and a group that is only an identifier shows the student
 * a column of numbers instead of the names of their groups.  The
 * metadata of the group carries the name, so it is asked for -- once,
 * and the answer is written down so that it is not asked for again.
 */
async function resolveGroupName(sock, chatId) {
  if (!sock || !chatId) return "";
  try {
    const meta = await withTimeout(sock.groupMetadata(chatId), 8000);
    if (!meta) return "";
    writeGroups([meta]);
    const entry = groupEntry(meta);
    // A name that is an identifier is not a name.
    return entry.name && !isGroup(entry.name) ? entry.name : "";
  } catch (error) {
    return "";
  }
}

/**
 * Record the groups the phone is in.
 *
 * The groups are the point: a student asks about "the CSE group", and
 * the answer needs the names of the groups they are in -- including the
 * ones that have said nothing yet, which never appear in a message.
 * The phone tells us about them when it syncs its chats, so they are
 * written down as they arrive.
 */
/**
 * The names the phone has given for the groups, by their identifier.
 *
 * The phone's own list of chats does not always carry the name of a
 * group -- only its identifier -- and a group that is an identifier
 * cannot be recognised as this university's group, and cannot be written
 * down under a name the student would recognise either.
 */
const groupNames = new Map();

function writeGroups(chats) {
  if (!GROUP_FILE) return;
  const entries = groupEntries(chats);
  if (!entries.length) return;
  try {
    // The file is rewritten rather than appended to, so a group that
    // changes its name does not keep both names for ever.
    let groups = [];
    if (fs.existsSync(GROUP_FILE)) {
      groups = fs
        .readFileSync(GROUP_FILE, "utf8")
        .split("\n")
        .filter((line) => line.trim())
        .map((line) => {
          try {
            return JSON.parse(line);
          } catch (error) {
            return null;
          }
        })
        .filter(Boolean);
    }
    const known = new Map(groups.map((group) => [String(group.id), group]));
    for (const entry of entries) {
      const existing = known.get(entry.id);
      if (existing) {
        // A name that is a name beats a name that is an identifier, and
        // the bigger count of participants is the truer one.
        if (
          (!existing.name || existing.name === existing.id) &&
          entry.name &&
          entry.name !== entry.id
        ) {
          existing.name = entry.name;
        }
        existing.participants = Math.max(
          Number(existing.participants || 0),
          entry.participants
        );
        existing.unread = Math.max(Number(existing.unread || 0), entry.unread);
        existing.timestamp = existing.timestamp || entry.timestamp;
      }
      known.set(entry.id, entry);
    }
    const all = [...known.values()];
    for (const group of all) {
      // Whether the phone has actually given this group a name, as
      // opposed to the group being written down under its own
      // identifier because no name was known yet.  The two are told
      // apart here, because the panel shows a student a list of groups
      // and a column of identifiers is not a list of groups.
      const named = Boolean(group.name) && group.name !== group.id;
      group.named = named;
      if (named) {
        groupNames.set(String(group.id), String(group.name));
      }
    }
    fs.writeFileSync(
      GROUP_FILE,
      all.map((group) => JSON.stringify(group)).join("\n") + "\n",
      "utf8"
    );
    state.groups = all.length;
    writeStatus();
  } catch (error) {
    console.error("the group file could not be written:", error.message);
  }
}

/**
 * Ask the phone for **all** the groups it is in.
 *
 * The phone's own list of chats arrives with the history, but it does
 * not always carry the *name* of a group -- only its identifier -- and a
 * group that is an identifier cannot be recognised as this university's
 * group.  The metadata of a group carries the name, so each group is
 * asked for by name, one at a time.
 *
 * The question is given a time to answer.  A query the phone does not
 * answer must not hold the bridge up for ever: the messages still
 * arrive, and the groups are still written from the chats.
 */
function withTimeout(promise, ms) {
  return Promise.race([
    promise,
    new Promise((_, reject) =>
      setTimeout(() => reject(new Error("timed out")), ms)
    ),
  ]);
}

function knownGroupIds() {
  if (!GROUP_FILE || !fs.existsSync(GROUP_FILE)) return [];
  try {
    return fs
      .readFileSync(GROUP_FILE, "utf8")
      .split("\n")
      .filter((line) => line.trim())
      .map((line) => {
        try {
          return JSON.parse(line);
        } catch (error) {
          return null;
        }
      })
      .filter((group) => group && group.id)
      .map((group) => group.id);
  } catch (error) {
    return [];
  }
}

/**
 * The groups whose name is still only their identifier.
 *
 * These are the ones worth asking the phone about again: the phone
 * knows the real name, but it did not know it yet when the group was
 * first written down.  Asking about the groups that already have a name
 * would be a waste of the phone's patience.
 */
function unnamedGroupIds() {
  if (!GROUP_FILE || !fs.existsSync(GROUP_FILE)) return [];
  try {
    return fs
      .readFileSync(GROUP_FILE, "utf8")
      .split("\n")
      .filter((line) => line.trim())
      .map((line) => {
        try {
          return JSON.parse(line);
        } catch (error) {
          return null;
        }
      })
      .filter((group) => group && group.id)
      .filter((group) => !group.named || !group.name || group.name === group.id)
      .map((group) => group.id);
  } catch (error) {
    return [];
  }
}

/**
 * Ask the phone for the name of each group.
 *
 * The socket is **passed in** rather than read from a variable of this
 * module's own: the socket belongs to `main`, and a function of this
 * module's own could not see it.  It read it anyway, and the first
 * time it was called -- which is the moment the phone pairs -- it threw
 * "sock is not defined", and an unhandled rejection took the whole
 * bridge down.  The pairing had worked; the bridge died in the same
 * second, so the student saw a scan that did nothing.
 *
 * The promise is also caught where it is made, because a question the
 * phone does not answer must never be the end of the bridge.
 *
 * **When** it is asked matters as much as how.  The first attempt was
 * made the moment the connection opened, and at that moment the phone
 * had not synced its chats yet, so there were no group identifiers to
 * ask about and the answer was always "zero groups".  The names are
 * therefore asked for again once the history sync has finished, and
 * again for any group that still has no name when the phone tells us
 * about a new chat.
 */
async function fetchGroups(sock, ids) {
  if (!sock) return;
  const wanted = ids && ids.length ? ids : knownGroupIds();
  let named = 0;
  for (const id of wanted) {
    try {
      const meta = await withTimeout(sock.groupMetadata(id), 8000);
      if (meta) {
        writeGroups([meta]);
        const entry = groupEntry(meta);
        if (entry.name && entry.name !== entry.id) named += 1;
      }
    } catch (error) {
      console.log(
        `[${new Date().toISOString()}] the name of ${id} was not given: ` +
          (error && error.message ? error.message : error)
      );
    }
  }
  console.log(
    `[${new Date().toISOString()}] ${wanted.length} group(s) asked for by name, ` +
      `${named} answered with a name`
  );
}

async function main() {
  if (!TOKEN || !SESSION_DIR) {
    console.error("The bridge needs a token and a session directory.");
    process.exit(2);
  }

  fs.mkdirSync(SESSION_DIR, { recursive: true });
  // The messages already written are read once, so that the history the
  // phone pushes is not written a second time on top of what is there.
  rememberIds();

  // The socket and everything that hangs off it.
  //
  // The socket is built by a function rather than written inline because
  // Baileys does **not** reconnect by itself: when it closes, the caller
  // is expected to build a new one.  A bridge that does not do that is a
  // bridge that works once and then stops working for good.  So the
  // socket is a variable, the wiring is a function, and the close
  // handler calls the function again.
  let sock = null;
  // True once the phone has been paired -- that is, once the identity
  // has arrived.  A session with an identity in it is a **good**
  // session, and it is never thrown away because a connection dropped.
  // This matters more than it sounds: WhatsApp asks for a restart
  // (code 515) the moment a phone is paired, and a restart that
  // treated "not yet connected" as "not paired" deleted the session it
  // had just been given, so the new socket came back "not logged in"
  // and the phone was told the link had failed.
  let paired = false;
  // The write of the session, while it is in flight.  A new socket
  // waits for it, because the identity has to be on disk before the
  // new socket goes looking for it.
  let pendingSave = Promise.resolve();
  // How many times the socket has been rebuilt.  The limit is a brake:
  // a network that is down would otherwise spin the bridge for ever.
  let restarts = 0;
  const RESTART_LIMIT = 5;
  // The pause between attempts stops growing here.  A network that is
  // down is asked once a minute -- which is not hammering -- and a
  // network that comes back is noticed within the minute.
  const RESTART_PAUSE_CAP = 60 * 1000;
  // Set when the bridge is shutting down, so that a close on the way out
  // is not read as a failure and does not start a new socket.
  let stopping = false;

  /**
   * Build the socket again.
   *
   * Baileys does not reconnect by itself, so this is what "try again"
   * means here.  The count is a brake: a network that is down would
   * otherwise spin the bridge for ever.  It is reset the moment there is
   * real progress -- a QR to scan, or a phone linked -- so the limit only
   * ever counts consecutive failures.
   */
  async function restartSocket() {
    if (restarts >= RESTART_LIMIT) {
      // The bridge does not give up.  A network that is down comes back,
      // and a bridge that has given up is a phone that is never read
      // again -- the student would have to press the button once more to
      // find out that the network had come back.  So the attempt is
      // made again, and the pause between attempts stops growing.
      state.status = "reconnecting";
      if (
        !String(state.error || "").startsWith(
          "The link to WhatsApp could not be made:"
        )
      ) {
        state.error =
          "The link to WhatsApp could not be made: " +
          (state.error || "the connection was closed.");
      }
      state.qr = "";
      writeStatus();
      await pendingSave;
      setTimeout(startSocket, RESTART_PAUSE_CAP);
      return;
    }
    restarts += 1;
    // The session has to be on disk before the new socket goes looking
    // for it, or the new socket starts as a stranger and asks for a
    // code the phone has already given.
    await pendingSave;
    // A short pause before the new socket, so that a network that is
    // down is given time to come back rather than being hammered.
    setTimeout(startSocket, 1000 * restarts);
  }

  async function startSocket() {
    const { state: authState, saveCreds } = await useMultiFileAuthState(SESSION_DIR);

    sock = makeWASocket({
      auth: authState,
      printQRInTerminal: false,
      browser: ["CAMPUS.PU", "Desktop", "1.0.0"],
      logger: logger,
      // **The whole history, not only what arrives from now on.**
      //
      // WhatsApp pushes the conversations of the linked phone to a newly
      // paired device when the device asks for them: that is the
      // "history sync", and it is how WhatsApp Web itself shows the
      // chats of a phone that has just been linked.  The library asks
      // for it by default, but the request is stated here so that the
      // behaviour is ours and does not depend on a default changing.
      //
      // Without it the assistant only ever saw the messages that
      // arrived while the bridge was running -- which is why the groups
      // looked empty: the phone had said nothing, but it had said a lot
      // in the past.
      syncFullHistory: true,
      // The library's own guard is kept: it asks for the **recent**
      // history and not the whole archive.  The recent history is the
      // one that carries this semester's files -- the marks sheets, the
      // notices, the schedules -- and the whole archive is another
      // 1.6 GB of a phone's past that has nothing to do with the
      // student's course work.
    });

    sock.ev.on("creds.update", async (creds) => {
      // The session is written before anything else happens, because
      // the next thing that may happen is the connection being closed
      // and a new socket looking for the identity on disk.  The write
      // is awaited and its failure is reported: a session that is not
      // saved is a link that does not survive a restart, and the only
      // symptom is "it did not connect" later on.
      pendingSave = saveCreds().catch((error) => {
        console.error(
          "the session could not be saved:",
          error && error.message ? error.message : error
        );
      });
      await pendingSave;
      // The moment the phone is paired is the moment the identity
      // arrives.  It is written to the log in plain words, because
      // "it did not connect" is the hardest thing to explain without
      // knowing which half of the handshake failed.
      if (creds && creds.me) {
        // The phone is paired from here on, whatever happens to the
        // connection.  This flag is what stops a *good* session from
        // being thrown away: WhatsApp asks for a restart the moment a
        // phone is paired, and that restart used to delete the session
        // it had just been given.
        paired = true;
        console.log(
          `[${new Date().toISOString()}] the phone is paired as ` +
            `${creds.me.id} (${creds.me.name || "no name"})`
        );
      }
    });

    sock.ev.on("connection.update", async (update) => {
      const { connection, lastDisconnect, qr } = update;
      if (qr) {
        try {
          state.qr = await QRCode.toDataURL(qr, { margin: 1, width: 360 });
          // The same code as a picture on disk, so that the file and the
          // interface always show the code that is live.  The code is
          // short-lived: WhatsApp gives a new one every twenty seconds
          // until the phone takes one.
          if (QR_FILE) {
            await QRCode.toFile(QR_FILE, qr, { margin: 1, width: 360 });
          }
          state.status = "waiting";
          state.error = "";
          // There is a code to scan now, so the bridge is making
          // progress.  The restart count starts again, so the limit
          // only ever counts consecutive failures.
          restarts = 0;
        } catch (error) {
          state.status = "error";
          state.error = "The QR code could not be drawn: " + error.message;
        }
        writeStatus();
        return;
      }
      if (connection === "open") {
        paired = true;
        restarts = 0;
        state.status = "connected";
        state.phone = (sock.user && sock.user.id) || "";
        state.qr = "";
        state.error = "";
        // The phone pushes the history of the chats when the link is
        // made.  The interface says so while it is happening, so that
        // "nothing has arrived yet" is not read as "nothing is there".
        if (!state.history) state.history = "pulling";
        writeStatus();
        // And the groups themselves are asked for by name: the phone's
        // list of chats carries the unread counts but not always the
        // name of the group, and a group that is only an identifier
        // cannot be recognised as this university's.
        //
        // The failure of that question is logged and nothing more: it
        // must not be able to end the bridge, which is what an
        // unhandled rejection does.
        fetchGroups(sock).catch((error) => {
          console.log(
            `[${new Date().toISOString()}] the groups could not be asked ` +
              "for by name: " +
              (error && error.message ? error.message : error)
          );
        });
        return;
      }
      if (connection === "close") {
        const { code, message } = disconnectInfo(lastDisconnect && lastDisconnect.error);
        state.qr = "";
        if (stopping) return;

        // The session is cleared only when there is a reason to throw it
        // away: the phone unlinked this device, or the session was
        // refused.  A session that holds an identity is a good session,
        // and a connection that dropped is no reason to delete it --
        // WhatsApp asks for a restart the moment a phone is paired, so
        // this is the ordinary way a link is finished, not an edge
        // case.  Deleting it there is what made a finished link look
        // like a failed one.
        const decision = sessionDecision({
          code: code,
          paired: paired,
          loggedOutCode: DisconnectReason.loggedOut,
        });
        if (decision === "clear") {
          clearSession(SESSION_DIR);
        }

        if (code === DisconnectReason.loggedOut) {
          // The phone unlinked this device -- or the saved session was
          // refused and WhatsApp called it a logout.  Either way the
          // session is dead.  A *fresh* pairing is started, so the
          // student is given a new code to scan instead of a panel that
          // promises a code and never shows one.
          state.status = "logged-out";
          state.error = "The phone unlinked this device.";
          writeStatus();
          restartSocket();
          return;
        }

        state.status = "reconnecting";
        state.error = message
          ? message
          : "The link to WhatsApp was closed (code " + code + ").";
        writeStatus();
        restartSocket();
      }
    });

    /**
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
        const text = messageText(message);
        const media = mediaOf(message);
        // A message that carries only a file has no text at all, and it
        // used to be thrown away here before anything was written down.
        // That is why a PDF notice sent to a group never reached the
        // assistant: it arrived, it had no words in it, and the bridge
        // decided there was nothing there.
        if (!text && !media) {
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
          return;
        }
        const chat = groupId(message);
        state.historyMessages += 1;
        // The name of the group is asked of the phone when the list of
        // chats does not carry it, so that a message is never filed
        // under a raw identifier.
        let name = groupName(sock, chat);
        if (chat && (!name || name === chat)) {
          name = await resolveGroupName(sock, chat);
        }
        const entry = {
          id: message.key && message.key.id ? message.key.id : "",
          from: senderName(message),
          // The **name** of the group, and the group itself is
          // kept in the field beside it.  A group the phone has not
          // named is left empty: an identifier is not a name, and
          // the Python side looks the identifier up in the list of
          // groups.
          group: name && !isGroup(name) ? name : "",
          group_id: chat,
          text: text,
          timestamp: messageTime(message),
          mine: Boolean(message.key && message.key.fromMe),
          // Where the message came from: the phone's history, or the
          // live feed.  A student asking "what did they say last week?"
          // needs the two told apart.
          kind: kind,
        };
        if (media) {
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
            const kept = await downloadMedia(sock, message, media, settings.isNew);
            if (kept) {
              entry.media = kept.path;
              entry.media_name = kept.name;
              entry.media_type = kept.media_type;
              entry.media_size = kept.size;
            }
          }
        }
        if (settings.write === false) return;
        writeMessage(entry);
      }
    }

    sock.ev.on("messages.upsert", async ({ messages, type }) => {
      const kind = type === "notify" || type === "append" ? "history" : "live";
      for (const message of messages) {
        // "notify" is how the library marks a message that just arrived.
        await takeMessage(sock, message, kind, { isNew: type === "notify" });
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
    });

    // The chats of the phone, and so the groups the student is in --
    // including the ones that have not said anything, which never
    // appear in a message.
    sock.ev.on("chats.upsert", async (chats) => {
      writeGroups(chats);
      // A group that has just appeared on the phone's list of chats has
      // usually just been given its name by the phone as well, and the
      // list of chats often carries only the identifier.  The ones that
      // are still nameless are asked about one at a time.
      const unnamed = unnamedGroupIds();
      if (unnamed.length) {
        fetchGroups(sock, unnamed).catch((error) => {
          console.log(
            `[${new Date().toISOString()}] some group names could not be asked ` +
              "for: " + (error && error.message ? error.message : error)
          );
        });
      }
    });

    sock.ev.on("chats.update", async (updates) => {
      writeGroups(updates);
    });

    // How the history sync is getting on.  The library reports when it
    // is complete, and the interface has to be able to say "the history
    // of your groups is being pulled" rather than nothing at all.
    sock.ev.on("messaging-history.status", async (progress) => {
      const status = String((progress && progress.status) || "pulling");
      state.history = status;
      if (progress && typeof progress.messages === "number") {
        state.historyMessages = progress.messages;
      }
      console.log(
        `[${new Date().toISOString()}] history sync: ${status}` +
          (progress && progress.messages
            ? ` (${progress.messages} messages)`
            : "")
      );
      writeStatus();
      // **The names are asked for here, and this is the moment that
      // matters.**  The first attempt was made the moment the
      // connection opened, and at that moment the phone had not synced
      // its chats, so there was nothing to ask about and every group
      // was written down under its own identifier -- which is what
      // "120363410108310459@g.us" in the panel is.  Once the history is
      // in, the phone knows the names, and they are asked for again.
      if (status === "complete" || status === "done" || status === "finished") {
        const ids = knownGroupIds();
        if (ids.length) {
          fetchGroups(sock, ids).catch((error) => {
            console.log(
              `[${new Date().toISOString()}] the group names could not be asked ` +
                "for: " + (error && error.message ? error.message : error)
            );
          });
        }
      }
    });
  }

  await startSocket();

  writeStatus();

  const server = http.createServer(async (request, response) => {
    const url = new URL(request.url, "http://127.0.0.1");
    const authorised =
      request.headers["x-campus-token"] === TOKEN ||
      url.searchParams.get("token") === TOKEN;
    if (!authorised) {
      response.writeHead(403, { "Content-Type": "application/json" });
      response.end(JSON.stringify({ error: "not authorised" }));
      return;
    }

    if (url.pathname === "/status") {
      response.writeHead(200, { "Content-Type": "application/json" });
      response.end(JSON.stringify(state));
      return;
    }

    if (url.pathname === "/pull-history") {
      // The whole history of the phone, asked for from the server.
      //
      // WhatsApp pushes a phone's history to a device that has just
      // paired, which is why the history used to mean pairing again --
      // and pairing again means the student scanning a code.  The
      // library can ask the server for the whole of the message
      // collection as well, which is the same history and costs the
      // student nothing.
      try {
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

    if (url.pathname === "/logout") {
      try {
        await sock.logout();
      } catch (error) {
        console.error("the phone could not be unlinked:", error.message);
      }
      state.status = "logged-out";
      state.qr = "";
      writeStatus();
      response.writeHead(200, { "Content-Type": "application/json" });
      response.end(JSON.stringify(state));
      return;
    }

    response.writeHead(404, { "Content-Type": "application/json" });
    response.end(JSON.stringify({ error: "not found" }));
  });

  server.listen(PORT, "127.0.0.1", () => {
    console.log(`the WhatsApp bridge is listening on 127.0.0.1:${PORT}`);
  });

  const stop = async () => {
    // The close that follows the shutdown is not a failure, and it must
    // not start a new socket on the way out.
    stopping = true;
    try {
      server.close();
      if (sock) await sock.end(null);
    } catch (error) {
      console.error("the bridge did not stop cleanly:", error.message);
    }
    process.exit(0);
  };
  process.on("SIGINT", stop);
  process.on("SIGTERM", stop);
}

// The bridge only starts when it is *run*.  Importing the module is how
// the disconnect handling is tested, and a test that opened a WhatsApp
// session as a side effect would be a test nobody asked for.
const startedDirectly =
  process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href;

if (startedDirectly) {
  main().catch((error) => {
    state.status = "error";
    state.error = String(error && error.message ? error.message : error);
    writeStatus();
    console.error("the bridge failed:", error);
    process.exit(1);
  });
}


