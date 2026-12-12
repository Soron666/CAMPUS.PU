/**
 * The phone's history: the time of a message, and the groups.
 *
 * This test is in JavaScript because the code it guards is in
 * JavaScript.  Two things were wrong, and both of them made the groups
 * look empty:
 *
 * * a message from the phone's history was filed with the time it was
 *   **received**, so "what did they say last week?" could not be told
 *   apart from "what is the latest?";
 * * the groups were only known from the messages, so a group the
 *   student is in and that has not said anything was not known at all.
 *
 * The module under test has no dependencies on purpose -- it must be
 * checkable without Node's packages installed and without a phone.
 */

import assert from "node:assert/strict";

import {
  chatName,
  groupEntries,
  groupEntry,
  groupId,
  isGroup,
  messageTime,
} from "../campus_pu/whatsapp_bridge/history.js";

const checks = [];

function check(name, run) {
  checks.push({ name, run });
}

// -- the time of a message ------------------------------------------------

check("a message carries the time it was sent", () => {
  const sent = new Date("2026-11-20T09:30:00.000Z");
  const time = messageTime({ messageTimestamp: sent });
  assert.equal(time, "2026-11-20T09:30:00.000Z");
});

check("the time in seconds is read as seconds", () => {
  const time = messageTime({ messageTimestamp: 1763627400 });
  assert.equal(time, new Date(1763627400 * 1000).toISOString());
});

check("a message with no time falls back to now", () => {
  const before = Date.now();
  const time = messageTime({});
  const after = Date.now();
  const stamp = Date.parse(time);
  assert.ok(stamp >= before - 1000 && stamp <= after + 1000);
});

check("a message of last week is not filed as having arrived now", () => {
  const week = new Date();
  week.setDate(week.getDate() - 7);
  const time = messageTime({ messageTimestamp: week });
  assert.ok(
    Date.parse(time) < Date.now() - 6 * 24 * 3600 * 1000,
    "a message of last week was filed as recent"
  );
});

// -- the groups -----------------------------------------------------------

check("a group is a group", () => {
  assert.equal(isGroup("123456@g.us"), true);
  assert.equal(isGroup("241000001@s.whatsapp.net"), false);
  assert.equal(isGroup(""), false);
});

// The protocol sometimes leaves the suffix off a group's
// identifier, and an identifier that has lost its suffix is
// eighteen digits long, which no phone number is.  A group that
// has lost its suffix is still a group.
check("a group that has lost its suffix is still a group", () => {
  assert.equal(isGroup("120363427483115102"), true);
  assert.equal(isGroup("120363427483115102@g.us"), true);
  assert.equal(isGroup("241000001@s.whatsapp.net"), false);
  assert.equal(isGroup("01712345678@s.whatsapp.net"), false);
});

check("the group of a message is found, and a one-to-one chat has none", () => {
  assert.equal(
    groupId({ key: { remoteJid: "123456@g.us" } }),
    "123456@g.us"
  );
  assert.equal(groupId({ key: { remoteJid: "241000001@s.whatsapp.net" } }), "");
});

// The phone is asked for the metadata of a group by its **full**
// identifier, so the suffix is put back on when it is missing.
check("the group of a message has its suffix back", () => {
  assert.equal(
    groupId({ key: { remoteJid: "120363427483115102" } }),
    "120363427483115102@g.us"
  );
  assert.equal(
    groupId({ key: { remoteJid: "120363427483115102@g.us" } }),
    "120363427483115102@g.us"
  );
  assert.equal(groupId({ key: { remoteJid: "241000001@s.whatsapp.net" } }), "");
});

check("the name of a chat is read from whichever field holds it", () => {
  assert.equal(chatName({ name: "CSE Weekend" }), "CSE Weekend");
  assert.equal(chatName({ subject: "CSE Weekend" }), "CSE Weekend");
  assert.equal(chatName({ notify: "CSE Weekend" }), "CSE Weekend");
  assert.equal(chatName({}), "");
});

// A number is not a name.  A group the phone has not named is
// written with no name at all, so that the student is never shown
// a column of identifiers where the names of their groups are.
check("a group with no name is written with no name at all", () => {
  const entry = groupEntry({ id: "123456@g.us" });
  assert.equal(entry.name, "");
  assert.equal(entry.id, "123456@g.us");
});

check("the groups of the phone include the ones that have said nothing", () => {
  const entries = groupEntries([
    { id: "1@g.us", name: "CSE Weekend", participants: ["a", "b"] },
    { id: "2@g.us", name: "Quiz Society" },
    { id: "3@s.whatsapp.net", name: "A friend" },
  ]);
  assert.equal(entries.length, 2);
  assert.deepEqual(
    entries.map((entry) => entry.name),
    ["CSE Weekend", "Quiz Society"]
  );
  assert.equal(entries[0].participants, 2);
});

check("a group that is told about twice is written once", () => {
  const entries = groupEntries([
    { id: "1@g.us", name: "CSE" },
    { id: "1@g.us", name: "CSE Weekend" },
  ]);
  assert.equal(entries.length, 1);
  assert.equal(entries[0].name, "CSE Weekend");
});

// The latest word of the phone about a group is not always a name.
// When it is not, the name the group had is kept.
check("a group told about twice keeps the name it had", () => {
  const entries = groupEntries([
    { id: "1@g.us", name: "CSE Weekend" },
    { id: "1@g.us" },
  ]);
  assert.equal(entries.length, 1);
  assert.equal(entries[0].name, "CSE Weekend");
});

let failed = 0;
for (const { name, run } of checks) {
  try {
    run();
    console.log(`  [PASS] ${name}`);
  } catch (error) {
    failed += 1;
    console.log(`  [FAIL] ${name}: ${error && error.message}`);
  }
}

console.log("");
console.log(
  `== bridge history: ${checks.length - failed}/${checks.length} checks passed ==`
);
process.exit(failed ? 1 : 0);
