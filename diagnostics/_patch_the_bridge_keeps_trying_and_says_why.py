"""Let the bridge keep trying, and let the panel say why it failed.

Two faults, both found from the panel the student sent: *"The WhatsApp
bridge could not be started."*

**The panel threw the reason away.**  The bridge had said, in its own
words, *"The link to WhatsApp could not be made: Connection Failure"* --
and the panel showed a sentence that says nothing about the cause.  The
words are in the status; they are simply not used.  The note the
student reads now carries them.

**The bridge gave up.**  It tried five times and then stopped for good.
A network that is down comes back, and a bridge that has given up is a
phone that is never read again -- the student would have to press the
button once more to find out that the network had come back.  So the
bridge keeps trying, and the pause between attempts stops growing at a
minute: a network that is down is asked once a minute, which is not
hammering, and a network that comes back is noticed within the minute.

Run this once; it is atomic per file.
"""

from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(r"C:\Users\Rasel-HR\.minimax-agent\projects\campus-pu")

LINK = ROOT / "campus_pu" / "integrations" / "whatsapp_link.py"

LINK_EDITS = (
    (
        """        state = str(payload.get("status") or "not-started")
        note = ""
        if stopped and state == "connected":
""",
        """        state = str(payload.get("status") or "not-started")
        note = ""
        if state == "error":
            # The bridge says **why** it failed, in its own words: "The
            # link to WhatsApp could not be made: Connection Failure".
            # A sentence that says only "the bridge could not be
            # started" is a sentence that says nothing, and the student
            # is left with no idea whether to wait, to press the button
            # again, or to look at their network.
            said = str(payload.get("error") or "").strip()
            note = said or STATES.get("error", "")
            if said:
                note = (
                    said + ". The bridge could not finish connecting to "
                    "WhatsApp from this machine, so the code never arrives. "
                    "Nothing was changed on your phone and nothing was sent "
                    "from it. The bridge keeps trying, so this clears itself "
                    "when the network comes back."
                )
        if stopped and state == "connected":
""",
    ),
)

BRIDGE = ROOT / "campus_pu" / "whatsapp_bridge" / "bridge.js"

BRIDGE_EDITS = (
    (
        """  const RESTART_LIMIT = 5;
""",
        """  const RESTART_LIMIT = 5;
  // The pause between attempts stops growing here.  A network that is
  // down is asked once a minute -- which is not hammering -- and a
  // network that comes back is noticed within the minute.
  const RESTART_PAUSE_CAP = 60 * 1000;
""",
    ),
    (
        """  async function restartSocket() {
    if (restarts >= RESTART_LIMIT) {
      state.status = "error";
      state.error =
        "The link to WhatsApp could not be made: " +
        (state.error || "the connection was closed.");
      state.qr = "";
      writeStatus();
      return;
    }
""",
        """  async function restartSocket() {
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
""",
    ),
)


def apply(path: pathlib.Path, edits, label: str) -> bool:
    """Put the changes into one file.  Nothing is written if one is missing."""

    raw = path.read_bytes().decode("utf-8")
    crlf = b"\r\n" in raw.encode("utf-8")
    text = raw.replace("\r\n", "\n")
    for old, new in edits:
        if old not in text:
            print(f"SKIPPED {label}: something was not found:")
            print("   ", old.strip().splitlines()[0][:100])
            return False
        text = text.replace(old, new, 1)
    data = text.encode("utf-8")
    if crlf:
        data = data.replace(b"\n", b"\r\n")
    path.write_bytes(data)
    print("patched", label)
    return True


def main() -> int:
    apply(LINK, LINK_EDITS, "whatsapp_link.py")
    apply(BRIDGE, BRIDGE_EDITS, "bridge.js")
    return 0


if __name__ == "__main__":
    sys.exit(main())
