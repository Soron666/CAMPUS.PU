/**
 * The bridge's own view of a disconnect.
 *
 * This test is in JavaScript because the bug it guards was in
 * JavaScript, and a Python test could not have caught it: the disconnect
 * reason arrives from Baileys as an **object**, and taking it for a
 * string turned every failure into "[object Object]" and made the
 * comparison with "the phone unlinked this device" never true.  A dead
 * session was therefore never cleared, and the bridge sat saying
 * "reconnecting" for ever while the student waited for a code that
 * could not come.
 *
 * The module under test has no dependencies on purpose -- it must be
 * checkable without Node's packages installed and without a phone.
 */

import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

import {
  disconnectInfo,
  clearSession,
  sessionDecision,
} from "../campus_pu/whatsapp_bridge/link_state.js";

const checks = [];

function check(name, run) {
  checks.push({ name, run });
}

// -- the disconnect reason ------------------------------------------------

check("the reason is read as a number, not as an object", () => {
  const info = disconnectInfo({
    output: { statusCode: 401, payload: { message: "logged out" } },
  });
  assert.equal(info.code, 401);
});

check("the message is the one Baileys wrote, not [object Object]", () => {
  const info = disconnectInfo({
    output: { statusCode: 401, payload: { message: "logged out" } },
  });
  assert.equal(info.message, "logged out");
  assert.notEqual(info.message, "[object Object]");
});

check("a plain error keeps its own message", () => {
  const info = disconnectInfo(new Error("Connection Failure"));
  assert.equal(info.message, "Connection Failure");
});

check("a status code on the error itself is read too", () => {
  const info = disconnectInfo({ statusCode: 515, message: "restart required" });
  assert.equal(info.code, 515);
  assert.equal(info.message, "restart required");
});

check("no error at all is not a crash", () => {
  const info = disconnectInfo(undefined);
  assert.equal(info.code, 0);
  assert.equal(info.message, "");
});

check("the reason never comes back as [object Object]", () => {
  const info = disconnectInfo({
    output: { statusCode: 428, payload: { message: "connection closed" } },
  });
  assert.ok(
    !String(info.message).includes("[object Object]"),
    "the message must be readable"
  );
});

// -- the dead session -----------------------------------------------------

check("a refused session is cleared, and the directory is left usable", () => {
  const directory = fs.mkdtempSync(path.join(os.tmpdir(), "campus-pu-session-"));
  fs.writeFileSync(path.join(directory, "creds.json"), '{"noise":true}');
  fs.mkdirSync(path.join(directory, "nested"));
  fs.writeFileSync(path.join(directory, "nested", "more.json"), "{}");

  const cleared = clearSession(directory);

  assert.equal(cleared, true);
  assert.ok(fs.existsSync(directory), "the directory has to be there for the new session");
  assert.deepEqual(fs.readdirSync(directory), [], "the old session has to be gone");
  fs.rmSync(directory, { recursive: true, force: true });
});

check("a directory that cannot be cleared is reported, not thrown", () => {
  const cleared = clearSession(path.join(os.tmpdir(), "campus-pu-missing", "\u0000bad"));
  assert.equal(cleared, false);
});

// -- what happens to the session when the connection closes ---------------

check("a paired session is kept when WhatsApp asks for a restart", () => {
  // This is the case that broke the link.  WhatsApp sends 515 --
  // "restart required" -- the moment a phone is paired, and the socket
  // closes.  Treating that as "not paired" deleted the session that had
  // just been saved, so the new socket came back "not logged in" and the
  // phone was told the link had failed after it had actually succeeded.
  assert.equal(sessionDecision({ code: 515, paired: true }), "keep");
});

check("a session that was never paired is cleared", () => {
  assert.equal(sessionDecision({ code: 515, paired: false }), "clear");
});

check("a session the phone unlinked is cleared whatever else", () => {
  assert.equal(sessionDecision({ code: 401, paired: true }), "clear");
  assert.equal(sessionDecision({ code: 401, paired: false }), "clear");
});

check("a connection that dropped keeps the session", () => {
  assert.equal(sessionDecision({ code: 428, paired: true }), "keep");
});

// -- run them -------------------------------------------------------------

let failed = 0;
for (const { name, run } of checks) {
  try {
    run();
    console.log("ok   " + name);
  } catch (error) {
    failed += 1;
    console.log("FAIL " + name);
    console.log("     " + (error && error.message ? error.message : error));
  }
}

console.log("");
console.log(
  failed === 0
    ? "bridge link_state: " + checks.length + " checks, 0 failed"
    : "bridge link_state: " + checks.length + " checks, " + failed + " failed"
);
process.exit(failed === 0 ? 0 : 1);
