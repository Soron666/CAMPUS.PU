"""Let the code arrive.

Found by linking a phone for real on this machine: the bridge takes
**eleven seconds** to load its library before it says anything, and the
link gave up after **three**.  So the student pressed "Show the code" and
was told "your phone is not linked yet", the panel stopped asking, and
the code arrived at nobody.

Three changes, all of them about the truth of the moment:

1. **A bridge that is running but has not spoken yet is "starting",**
   not "not started".  Saying "not started" is a lie, and it is the
   kind of lie that stops the panel from asking again.

2. **The request does not wait for the code.**  It starts the bridge and
   answers at once; the panel asks again every two and a half seconds
   until the code is there.  A browser that waits half a minute for a
   button is a browser that looks broken.

3. **The panel keeps asking** until the phone is linked, and stops only
   when there is nothing to wait for -- the bridge is not installed, or
   it has failed.

Run this once; it is atomic per file.
"""

from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(r"C:\Users\Rasel-HR\.minimax-agent\projects\campus-pu")

LINK = ROOT / "campus_pu" / "integrations" / "whatsapp_link.py"

LINK_EDITS = (
    (
        """        payload = self._ask("/status")
        stopped = False
        if not payload:
            # The bridge is not answering.  It may not be running; the
            # status file says where it got to before it stopped.
            payload = self._status_from_file()
            stopped = True
        state = str(payload.get("status") or "not-started")
""",
        """        payload = self._ask("/status")
        stopped = False
        if not payload:
            # The bridge is not answering.  It may not be running; the
            # status file says where it got to before it stopped.
            payload = self._status_from_file()
            stopped = True
            if not payload and self.running:
                # It **is** running, but it has not said anything yet.
                # The library it loads is heavy and the first status
                # comes ten seconds or so after the process starts.
                # Saying "not started" then is a lie -- and it is the
                # kind of lie that stops the panel from asking again,
                # so the code would arrive at nobody.
                return LinkStatus(
                    state="starting",
                    group_list=self._groups(),
                    note=(
                        "The bridge is starting. The code appears in a few "
                        "seconds -- the first time can take a little while, "
                        "because the phone's own library is loaded."
                    ),
                )
        state = str(payload.get("status") or "not-started")
""",
    ),
)

APP = ROOT / "campus_pu" / "api" / "app.py"

APP_EDITS = (
    (
        """        user = accounts.require_user(request)
        status = accounts.whatsapp_link.start()
        if status.state not in ("not-installed", "error"):
""",
        """        user = accounts.require_user(request)
        # The bridge is started and the answer comes straight back.  The
        # code arrives ten seconds or so later -- the bridge loads a heavy
        # library before it says anything -- and a request that waited
        # for it would look broken to the student pressing the button.
        # The panel asks again every two and a half seconds instead.
        status = accounts.whatsapp_link.start(wait_for_code=False)
        if status.state not in ("not-installed", "error"):
""",
    ),
)

JS = ROOT / "campus_pu" / "api" / "web" / "app.js"

JS_EDITS = (
    (
        """      // Keep asking while there is something to wait for: the bridge
      // is starting, or a code is waiting to be scanned.
      if (data.state === "waiting" || data.state === "starting") {
        if (!timer) {
          timer = setInterval(refresh, 2500);
        }
      } else {
        stopPolling();
      }
""",
        """      // Keep asking while there is something to wait for: the bridge
      // is starting, a code is waiting to be scanned, or the bridge is
      // being brought back after it died.  It stops only when there is
      // nothing left to wait for -- the bridge is not installed, or it
      // has failed and only the student can fix that.
      if (data.state === "not-installed" || data.state === "error") {
        stopPolling();
      } else if (!timer) {
        timer = setInterval(refresh, 2500);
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
    apply(APP, APP_EDITS, "api/app.py")
    apply(JS, JS_EDITS, "app.js")
    return 0


if __name__ == "__main__":
    sys.exit(main())
