/**
 * The history of the phone: what a message is, when it was sent, and
 * which chat it belongs to.
 *
 * The module has no dependencies on purpose.  It must be checkable
 * without Node's packages installed and without a phone -- the bug it
 * guards was in JavaScript, and a Python test could not have caught it.
 *
 * Two things were wrong before, and both of them made the groups look
 * empty:
 *
 * * **The time of a message was the time it was received.**  A message
 *   from last week came out of the phone's history and was filed as
 *   having arrived a moment ago, so "what did they say last week?" and
 *   "what is the latest?" could not be told apart.
 * * **The groups were only known from the messages.**  A group the
 *   student is in and that has not said anything never appears in a
 *   message, so it never appeared at all -- and "which groups am I in?"
 *   had no answer.
 */

/** The kinds of chat the phone knows about. */
const GROUP_SUFFIX = "@g.us";
/** A group's identifier with the suffix left off. */
const GROUP_ID = /^120363\d{9,}$/;

/**
 * The time a message was sent, in the message's own words.
 *
 * The protocol carries the time in seconds, and some messages carry a
 * Date.  A message with neither is filed as having arrived now, which
 * is the best that can be done for it.
 */
export function messageTime(message) {
  const stamp = message && message.messageTimestamp;
  if (stamp instanceof Date && !Number.isNaN(stamp.getTime())) {
    return stamp.toISOString();
  }
  if (typeof stamp === "number" && Number.isFinite(stamp)) {
    return new Date(stamp * 1000).toISOString();
  }
  return new Date().toISOString();
}

/**
 * The name of a chat, whichever field of it holds the name.
 *
 * The shape of a chat has changed over the versions of the protocol
 * library, so every place the name could be is tried.
 */
export function chatName(chat) {
  if (!chat) return "";
  return String(
    chat.name || chat.subject || chat.notify || chat.pushName || ""
  ).trim();
}

/**
 * Is this chat identifier a group?
 *
 * The protocol usually writes the suffix "@g.us" on the end of a
 * group's identifier, and sometimes leaves it off -- and an identifier
 * that has lost its suffix is eighteen digits long, which no phone
 * number is.
 *
 * So both are recognised.  A group that has lost its suffix is still a
 * group, and treating it as a one-to-one chat is what put the group's
 * identifier where the name of the group should have been -- and, when
 * the message carried no name of its own, where the name of whoever
 * sent it should have been.
 */
export function isGroup(id) {
  const text = String(id || "").trim();
  if (!text) return false;
  if (text.endsWith(GROUP_SUFFIX)) return true;
  return GROUP_ID.test(text);
}

/**
 * The group a message belongs to, or "" for a one-to-one chat.
 *
 * The suffix is put back on when it is missing, because the phone is
 * asked for the metadata of a group by its **full** identifier: the
 * metadata of "120363427483115102" is not what the phone keeps, and
 * asking for it returns nothing.
 */
export function groupId(message) {
  const key = (message && message.key) || {};
  const sender = String(key.remoteJid || "");
  if (!isGroup(sender)) return "";
  return sender.endsWith(GROUP_SUFFIX) ? sender : sender + GROUP_SUFFIX;
}

/**
 * The record of one group, as it is written down.
 *
 * The id is what identifies the group; the name is what the student
 * calls it.  A group with no name is still a group, and is written with
 * its id in place of a name.
 *
 * The participants and the unread count are read as loosely as they can
 * be read, because the shape of a chat is not the same in every place
 * it comes from: the phone's own list of chats gives a count, and the
 * metadata of a group gives a list.
 */
export function groupEntry(chat) {
  const id = String((chat && chat.id) || "");
  // A group with no name is a group with **no name**.  Writing the
  // identifier down in its place gives the student a column of
  // numbers where the names of their groups should be, and a number
  // is not a name.
  const name = chatName(chat);
  let participants = 0;
  if (chat && Array.isArray(chat.participants)) {
    participants = chat.participants.length;
  } else if (chat && chat.participants && typeof chat.participants === "object") {
    const length = Number(chat.participants.length);
    if (Number.isFinite(length)) participants = length;
  }
  const stamp = chat && chat.conversationTimestamp;
  const timestamp =
    typeof stamp === "number" && Number.isFinite(stamp)
      ? new Date(stamp * 1000).toISOString()
      : "";
  const unread = Number((chat && chat.unreadCount) || 0);
  return {
    id: id,
    name: name,
    participants: participants,
    unread: Number.isFinite(unread) ? unread : 0,
    timestamp: timestamp,
  };
}

/**
 * The groups of a list of chats, one entry per group.
 *
 * A chat that is not a group is skipped, and a group that appears twice
 * is written once -- the last one wins, because the last one is the
 * one the phone has just told us about.
 */
export function groupEntries(chats) {
  const seen = new Map();
  for (const chat of chats || []) {
    if (!chat || !isGroup(chat.id)) continue;
    const entry = groupEntry(chat);
    if (!entry.id) continue;
    const existing = seen.get(entry.id);
    if (existing) {
      // A group told about twice is one group.  The latest word of the
      // phone about its name is the current name -- unless the latest
      // has no name at all, in which case the name that is a name is
      // kept.
      if (!entry.name && existing.name) {
        entry.name = existing.name;
      }
      entry.participants = Math.max(existing.participants, entry.participants);
      entry.unread = Math.max(existing.unread, entry.unread);
      entry.timestamp = existing.timestamp || entry.timestamp;
    }
    seen.set(entry.id, entry);
  }
  return [...seen.values()];
}
