"""Ask the service to pull the phone's history again.

WhatsApp pushes a phone's history to a device that has just paired, so
the history is pulled by pairing again -- and the student scans the code
the panel then shows.

The script signs in as the student, asks the service to pull the
history, and says what came back.  The session is never printed.

Run:
    python diagnostics/_pull_the_history.py
"""

from __future__ import annotations

import json
import pathlib
import sys
import urllib.request

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
sys.path.insert(0, str(INSTALL))

BASE = "http://127.0.0.1:8077"
STUDENT = "241337037@student.presidency.edu.bd"


def session_cookie() -> str:
    from campus_pu.accounts import AccountStore
    from campus_pu.config import Settings

    settings = Settings.from_env()
    store = AccountStore(
        pathlib.Path(settings.accounts_db),
        master_key=pathlib.Path(settings.accounts_key),
    )
    try:
        user = store.get_user_by_email(STUDENT)
        return store.start_session(user)
    finally:
        store.close()


def main() -> int:
    session = session_cookie()
    request = urllib.request.Request(
        BASE + "/api/whatsapp/history",
        data=b"{}",
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Cookie": f"campus_pu_session={session}",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=300) as answer:
            body = answer.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as error:
        body = error.read().decode("utf-8", "replace")
        print(f"the service said: {error.code}")
        print(body)
        return 1
    try:
        print(json.dumps(json.loads(body), indent=2))
    except json.JSONDecodeError:
        print(body)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
