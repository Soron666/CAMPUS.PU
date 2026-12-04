/**
 * Take the history the library threw away, and the files in it.
 *
 * The library's default configuration refuses the `FULL` history sync --
 * the blob that carries a phone's whole history -- and processes the
 * rest.  The bridge now asks for it by name, but the blob the server
 * sent on the last pairing is still in the bridge's own log: the
 * notification carries the media key and the direct path of the file
 * that holds the history.
 *
 * So this reads those notifications out of the log, downloads the
 * history the way the library downloads it, decodes it, and looks
 * through the messages for the files the student asked about.
 *
 * It writes the files it finds into the bridge's media folder, with the
 * name they were sent under, so the reader picks them up as what they
 * are.
 *
 * Usage:
 *   node diagnostics/_take_the_full_history.mjs <baileys lib> <log> <media dir> [name]
 */

import fs from "node:fs";
import path from "node:path";
import zlib from "node:zlib";
import { promisify } from "node:util";
import { pathToFileURL } from "node:url";

const inflate = promisify(zlib.inflate);

const [libPath, logPath, mediaDir, wanted] = process.argv.slice(2);

if (!libPath || !logPath || !mediaDir) {
  console.error(
    "usage: node _take_the_full_history.mjs <baileys lib> <bridge log> <media dir> [name]"
  );
  process.exit(2);
}

const { downloadContentFromMessage, toBuffer, proto } = await import(
  pathToFileURL(path.join(libPath, "lib", "index.js")).href
);

/** Every history notification the bridge's log holds. */
function fullSyncs() {
  const found = [];
  const text = fs.readFileSync(logPath, "utf8");
  for (const line of text.split("\n")) {
    const start = line.indexOf('{"key"');
    if (start < 0) continue;
    if (!line.includes("historySyncNotification")) continue;
    let message;
    try {
      message = JSON.parse(line.slice(start));
    } catch (error) {
      continue;
    }
    const notification =
      message.message &&
      message.message.protocolMessage &&
      message.message.protocolMessage.historySyncNotification;
    if (!notification) continue;
    if (!notification.mediaKey || !notification.directPath) continue;
    found.push({ message, notification });
  }
  return found;
}

/** The file a message carries, whatever wrapper it arrived in. */
function fileOf(content) {
  if (!content) return null;
  const kinds = [
    ["documentMessage", "document"],
    ["imageMessage", "image"],
    ["videoMessage", "video"],
    ["audioMessage", "audio"],
    ["stickerMessage", "image"],
  ];
  for (const [field, kind] of kinds) {
    const media = content[field];
    if (media && typeof media === "object") return { kind, media };
  }
  for (const wrapper of [
    "documentWithCaptionMessage",
    "viewOnceMessage",
    "ephemeralMessage",
    "editedMessage",
    "associatedChildMessage",
  ]) {
    const inner = content[wrapper];
    if (inner && inner.message) {
      const found = fileOf(inner.message);
      if (found) return found;
    }
  }
  return null;
}

async function downloadHistory(notification) {
  const stream = await downloadContentFromMessage(
    { mediaKey: notification.mediaKey, directPath: notification.directPath },
    "md-msg-hist"
  );
  const raw = await toBuffer(stream);
  const plain = await inflate(raw);
  return proto.HistorySync.decode(plain);
}

/** The day a timestamp names, or "?". */
function dayOf(value) {
  const number = Number(value || 0);
  if (!number || !Number.isFinite(number)) return "?";
  const date = new Date(number * 1000);
  if (Number.isNaN(date.getTime())) return "?";
  return date.toISOString().slice(0, 10);
}

async function main() {
  const notifications = fullSyncs();
  console.log(`the log holds ${notifications.length} FULL history notification(s)`);
  if (!notifications.length) {
    console.log("there is nothing to take");
    return 0;
  }

  const files = [];
  const seen = new Set();
  for (const entry of notifications) {
    let data;
    try {
      data = await downloadHistory(entry.notification);
    } catch (error) {
      console.log(
        `  the history of chunk ${entry.notification.chunkOrder} could not be downloaded: ${
          error && error.message ? error.message : error
        }`
      );
      continue;
    }
    const chats = data.chats || data.conversations || [];
    let messages = 0;
    let newest = 0;
    let oldest = Number.MAX_SAFE_INTEGER;
    let shown = false;
    for (const chat of chats) {
      for (const item of chat.messages || []) {
        messages += 1;
        if (!shown) {
          shown = true;
          const whole = item.message || item;
          console.log(
            `    a message from the history holds: ${Object.keys(whole).join(", ")}`
          );
          console.log(
            `    and its content holds: ${Object.keys(whole.message || {}).join(", ")}`
          );
        }
        // The message in a history blob holds the message itself, and the
        // message holds its content.
        const whole = item.message || item;
        const stamp = Number(whole.messageTimestamp || 0);
        if (stamp > newest) newest = stamp;
        if (stamp && stamp < oldest) oldest = stamp;
        const content = whole.message || (item.messageMessage && item.messageMessage);
        const file = fileOf(content);
        if (!file) continue;
        const media = file.media;
        const name = String(media.fileName || media.title || "");
        const caption = String(media.caption || "");
        const when = whole.messageTimestamp
          ? new Date(whole.messageTimestamp * 1000).toISOString()
          : "";
        const mark = `${chat.id}|${whole.key && whole.key.id}`;
        if (seen.has(mark)) continue;
        seen.add(mark);
        files.push({
          chat: chat.id,
          id: whole.key && whole.key.id,
          kind: file.kind,
          name,
          caption,
          mimetype: String(media.mimetype || ""),
          size: Number(media.fileLength || 0),
          when: when,
          mediaKey: media.mediaKey,
          directPath: media.directPath,
          syncType: entry.notification.syncType,
        });
      }
    }
    console.log(
      `  chunk ${entry.notification.chunkOrder} (${entry.notification.syncType}): ` +
        `${chats.length} chat(s), ${messages} message(s), ` +
        `from ${dayOf(oldest)} to ${dayOf(newest)}`
    );
  }

  const withFiles = files.filter((file) => file.mediaKey && file.directPath);
  console.log(`the history holds ${withFiles.length} file(s)`);

  // What the disk would cost: the bridge keeps a file up to 25 MB, so
  // the bigger ones are never fetched.
  const LIMIT = 25 * 1024 * 1024;
  const kept = withFiles.filter((file) => file.size <= LIMIT);
  const bytes = kept.reduce((total, file) => total + file.size, 0);
  console.log(
    `  ${kept.length} file(s) are within the 25 MB limit, ${(bytes / 1048576).toFixed(1)} MB in all`
  );
  const byKind = {};
  for (const file of withFiles) {
    byKind[file.kind] = byKind[file.kind] || { count: 0, bytes: 0 };
    byKind[file.kind].count += 1;
    byKind[file.kind].bytes += file.size;
  }
  for (const [kind, info] of Object.entries(byKind)) {
    console.log(
      `  ${kind}: ${info.count} file(s), ${(info.bytes / 1048576).toFixed(1)} MB`
    );
  }
  const names = {};
  for (const file of withFiles) {
    const stem = (file.name || "(no name)").replace(/\.[A-Za-z0-9]+$/, "").slice(0, 28);
    names[stem] = (names[stem] || 0) + 1;
  }
  const common = Object.entries(names)
    .sort((a, b) => b[1] - a[1])
    .slice(0, 8);
  console.log(`  the most repeated names: ${common.map(([n, c]) => `${n} (${c})`).join(", ")}`);

  // What each kind of sync would bring on its own: the recent one and
  // the whole archive.
  for (const kind of ["RECENT", "FULL"]) {
    const mine = withFiles.filter((file) => file.syncType === kind);
    const mineBytes = mine
      .filter((file) => file.size <= LIMIT)
      .reduce((total, file) => total + file.size, 0);
    console.log(
      `  the ${kind} sync alone: ${mine.length} file(s), ${(mineBytes / 1048576).toFixed(1)} MB`
    );
  }
  for (const file of withFiles) {
    console.log(
      `  ${file.when} ${file.kind} "${file.name}" ${file.caption} (${file.size} bytes) ${
        file.mimetype
      }`
    );
  }

  if (!wanted) {
    console.log("no name was asked for, so nothing was written");
    return 0;
  }

  fs.mkdirSync(mediaDir, { recursive: true });
  let written = 0;
  for (const file of withFiles) {
    if (!file.name.toLowerCase().includes(wanted.toLowerCase())) continue;
    const stream = await downloadContentFromMessage(
      { mediaKey: file.mediaKey, directPath: file.directPath },
      file.kind
    );
    const buffer = await toBuffer(stream);
    if (!buffer || !buffer.length) {
      console.log(`  "${file.name}" could not be downloaded`);
      continue;
    }
    const target = path.join(mediaDir, file.name);
    fs.writeFileSync(target, buffer);
    console.log(`  kept ${file.name} (${buffer.length} bytes) -> ${target}`);
    written += 1;
  }
  if (!written) console.log(`  nothing in the history is called "${wanted}"`);
  return 0;
}

process.exit(await main());
