"""Does a connection stay with the student?

"Once a user connects WhatsApp, Google etc it stays saved to that
user, so the user does not have to connect it every time."

So this asks the running service what it thinks is connected, for the
signed-in student, and prints it -- the account name, the state and
the hint, and never a secret.  Run it twice, with a restart of the
service in between, and the two answers are the proof.
"""

from __future__ import annotations

import json
import pathlib
import sys
import urllib.request
from pathlib import Path

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
BASE = "http://127.0.0.1:8077"

sys.path.insert(0, str(INSTALL))


def token() -> str:
    """A session for the student, from the place the accounts now live."""

    from campus_pu.accounts import AccountStore
    from campus_pu.config import Settings

    settings = Settings.from_env()
    store = AccountStore(
        Path(settings.accounts_db),
        master_key=Path(settings.accounts_key),
    )
    try:
        for user in store.list_users():
            return store.start_session(user)
    finally:
        store.close()
    return ""


def get(path: str, cookie: str) -> dict:
    request = urllib.request.Request(
        BASE + path,
        headers={"Cookie": f"campus_pu_session={cookie}"},
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.loads(response.read().decode("utf-8", "replace"))


def main() -> int:
    cookie = token()
    if not cookie:
        print("FAILED: there is no account to sign in with")
        return 1
    data = get("/me/connectors", cookie)
    connectors = data.get("connectors") or data
    lines = []
    for name, entry in sorted(connectors.items()):
        if not isinstance(entry, dict):
            continue
        bits = [f"connected={entry.get('connected')}"]
        for key in ("account", "hint", "state", "signed_in", "password_kept", "method"):
            if entry.get(key) not in (None, "", False):
                bits.append(f"{key}={entry.get(key)}")
        if entry.get("connected_at"):
            bits.append(f"connected_at={entry.get('connected_at')}")
        lines.append(f"{name:10} " + "  ".join(bits))
    text = "\n".join(lines)
    path = pathlib.Path(__file__).with_name("_the_connectors_now.txt")
    path.write_text(text, encoding="utf-8")
    print(text)
    print()
    print("written:", path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
