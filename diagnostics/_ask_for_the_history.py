"""Ask the phone for its whole history again -- without a new scan.

WhatsApp pushes a phone's history to a device that has just paired, so
the only way to get the history again used to be to pair again, which
means the student scanning a code.  The bridge can also ask the server
for the whole of the message collection, which is the same history and
costs the student nothing.

The token is read from the account's own store, decrypted with the
master key, and used.  It is **not** printed: the script says what came
back, not what it was sent.
"""

from __future__ import annotations

import json
import sys
import urllib.request
from pathlib import Path

LIVE = Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
if str(LIVE) not in sys.path:
    sys.path.insert(0, str(LIVE))

from campus_pu import secrets as secret_box  # noqa: E402


def main() -> int:
    root = Path.home() / "AppData" / "Local" / "CAMPUS.PU"
    # The bridge's own token is kept with the key of the **installation**,
    # which is the one beside the project's own data folder -- not the
    # key of the accounts, which is a different key in a different place.
    key_path = LIVE / "data" / "master.key"
    token_path = root / "phone" / "token"
    if not key_path.exists() or not token_path.exists():
        print("the phone is not linked on this machine")
        return 1
    master = secret_box.load_or_create_master_key(key_path)
    token = secret_box.decrypt(token_path.read_text(encoding="utf-8").strip(), master)

    request = urllib.request.Request(
        "http://127.0.0.1:8787/pull-history",
        headers={"x-campus-token": token},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=90) as answer:
            body = answer.read().decode("utf-8", "replace")
    except Exception as error:  # noqa: BLE001 - the bridge may not be up
        print(f"the bridge did not answer: {error}")
        return 1
    try:
        print(json.dumps(json.loads(body), indent=2))
    except json.JSONDecodeError:
        print(body)
    return 0


if __name__ == "__main__":
    sys.exit(main())
