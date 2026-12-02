"""What does the phone card say, exactly?

The student sent a picture of the panel: *"Your phone -- NOT LINKED --
The WhatsApp bridge could not be started."*  This presses the same
button and reads what the card would say now, word for word.

It signs in as the student, presses "Show the code", waits for the
bridge to load its library and try to reach WhatsApp, and prints the
state, the note and the error -- the three things the card is made of.

Usage:
    python diagnostics/_check_what_the_phone_card_says.py
"""

from __future__ import annotations

import json
import pathlib
import sys
import time
import urllib.request

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
BASE = "http://127.0.0.1:8077"
STUDENT = "241337037@student.presidency.edu.bd"

sys.path.insert(0, str(INSTALL))


def call(path: str, method: str = "GET", session: str = ""):
    request = urllib.request.Request(
        BASE + path,
        method=method,
        headers={"Cookie": f"campus_pu_session={session}"},
    )
    with urllib.request.urlopen(request, timeout=120) as response:
        body = response.read().decode("utf-8", "replace")
        return json.loads(body) if body else {}


def main() -> int:
    from campus_pu.accounts import AccountStore
    from campus_pu.config import Settings

    settings = Settings.from_env()
    store = AccountStore(
        pathlib.Path(settings.accounts_db),
        master_key=pathlib.Path(settings.accounts_key),
    )
    try:
        user = store.get_user_by_email(STUDENT)
        session = store.start_session(user)
    finally:
        store.close()
    print("signed in as", STUDENT)

    print("\n-- pressing 'Show the code' --")
    body = call("/api/whatsapp/link", "POST", session)
    print("  state:", body.get("state"))

    print("  waiting for the bridge to load and to reach WhatsApp...")
    for _ in range(30):
        time.sleep(3)
        body = call("/api/whatsapp/link", session=session)
        if body.get("state") in ("waiting", "connected", "error", "logged-out"):
            break
        print("   ", body.get("state"))

    print("\n-- what the card says --")
    print("  badge :", "linked" if body.get("linked") else "not linked")
    print("  state :", body.get("state"))
    print("  note  :", body.get("note"))
    if body.get("error"):
        print("  error :", body.get("error"))
    print("  owner :", body.get("owner"), "| mine:", body.get("mine"))
    print("  a code is waiting:", bool(body.get("qr")))

    connectors = call("/me/connectors", session=session).get("connectors") or {}
    print("\n-- the panel's connections --")
    for name in sorted(connectors):
        entry = connectors[name]
        print(f"  {name:10} connected={entry.get('connected')} {entry.get('hint') or ''}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
