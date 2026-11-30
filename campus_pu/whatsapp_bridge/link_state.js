/**
 * What the bridge knows about the state of the link, with no dependencies.
 *
 * This file holds the two pieces of the bridge's thinking that are pure
 * -- they take a value in and give a value back, and they need neither
 * the network nor Baileys.  They are here rather than inside
 * ``bridge.js`` for one reason: a test has to be able to check them
 * without a WhatsApp account and without the packages installed, and
 * ``bridge.js`` needs both of those the moment it is imported.
 *
 * The disconnect handling is here because it was **wrong**, and the wrong
 * version was invisible.  Baileys hands the reason over as an *object*
 * -- ``{ statusCode, payload }`` -- and taking it for a string gives
 * "[object Object]" to the student, and makes the one comparison that
 * matters -- the one that has to clear a dead session -- never true.
 */

import fs from "node:fs";

/**
 * What the disconnect actually said, in words that can be shown.
 *
 * The code is read as a number, because that is how it is compared with
 * Baileys' own ``DisconnectReason``.  The message is taken out of the
 * payload, where Baileys puts it, and falls back to the error's own
 * message.
 */
export function disconnectInfo(error) {
  if (!error) return { code: 0, message: "" };
  const output = error.output || {};
  const payload = output.payload || {};
  const code = Number(output.statusCode || error.statusCode || 0);
  const message = String(
    payload.message || error.message || output.reason || ""
  );
  return { code, message };
}

/**
 * Forget the linked session.
 *
 * A session that WhatsApp will not accept is worse than no session at
 * all: it fails to connect every time, so the panel promises a code and
 * never shows one, and the student has no way out of that but to give up
 * on the feature.  Pairing again from an empty session is the way out,
 * and it costs the student one more scan.
 */
export function clearSession(directory) {
  try {
    fs.rmSync(directory, { recursive: true, force: true });
    fs.mkdirSync(directory, { recursive: true });
    return true;
  } catch (error) {
    // A session that cannot be cleared is reported by the bridge, not
    // thrown: the bridge's job is to keep the student informed, and it
    // cannot do that from a dead process.
    console.error("the session could not be cleared:", error.message);
    return false;
  }
}

/**
 * What to do with the saved session when the connection closes.
 *
 * Three answers, and the middle one is the one that matters:
 *
 * * the phone unlinked this device (401) -- the session is dead and
 *   goes;
 * * the phone has been paired -- the session is **good**, and a
 *   connection that dropped is no reason to throw it away.  WhatsApp
 *   asks for a restart the moment a phone is paired, so this case is
 *   not an edge case: it is the ordinary way a link is finished.
 * * nothing was ever paired -- the session was refused, and it goes.
 *
 * Getting the middle one wrong is how a finished link was undone: the
 * restart deleted the session it had just been given, the new socket
 * came back "not logged in", and the phone was told the link had
 * failed -- after it had actually succeeded.
 */
export function sessionDecision({ code, paired, loggedOutCode = 401 }) {
  if (code === loggedOutCode) return "clear";
  if (paired) return "keep";
  return "clear";
}
