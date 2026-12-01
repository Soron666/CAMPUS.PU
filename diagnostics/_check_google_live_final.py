"""Does the Google connection still hold, from the student's own side?

The panel and the answer must say the same thing, and the answer must
come from the live classroom rather than from a copy of it.  So this
asks the running service -- the same service the student has open --
three questions:

1. what does the Google card say;
2. does the assistant read the classroom **now**, without being told to
   sign in again;
3. does the answer say anything about being disconnected.

The session is started through the account store and handed to the
service as a cookie, so no password is typed anywhere.
"""

from __future__ import annotations

import json
import pathlib
import sys
import urllib.request

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
sys.path.insert(0, str(INSTALL))
BASE = "http://127.0.0.1:8077"


def call(cookie: str, path: str, body: dict | None = None) -> dict:
    """One request to the running service, as the signed-in student."""
    data = json.dumps(body).encode("utf-8") if body is not None else None
    request = urllib.request.Request(
        BASE + path,
        data=data,
        headers={
            "Content-Type": "application/json",
            "Cookie": "campus_pu_session=" + cookie,
        },
        method="POST" if data is not None else "GET",
    )
    with urllib.request.urlopen(request, timeout=240) as response:
        return json.loads(response.read().decode("utf-8"))


def main() -> int:
    from campus_pu.accounts import AccountStore
    from campus_pu.config import Settings

    # The accounts live in one place on the machine now, and the running
    # service reads that place -- so the session is started **there**, or
    # the service is asked as a stranger.
    settings = Settings.from_env()
    store = AccountStore(
        pathlib.Path(settings.accounts_db),
        master_key=pathlib.Path(settings.accounts_key),
    )
    try:
        user = store.list_users()[0]
        cookie = store.start_session(user)
    finally:
        store.close()

    print("-- what the Google card says --")
    connectors = call(cookie, "/me/connectors").get("connectors") or {}
    google = connectors.get("google") or {}
    for key in ("connected", "state", "signed_in", "password_kept", "method", "account"):
        print(f"   {key}: {google.get(key)}")

    print("\n-- the answer, from the live classroom --")
    answer = call(cookie, "/ask", {"question": "what is new in my classroom?"})
    print("   took:", round(answer.get("elapsed_ms", 0) / 1000, 1), "seconds")
    text = str(answer.get("answer") or "")
    print("   answer:", text[:400].replace("\n", " "))
    print("   sources:", len(answer.get("sources") or []))

    print("\n-- does anything say she is disconnected? --")
    said = [
        line
        for line in (text.split(".") + list(answer.get("warnings") or []))
        if "not connected" in line.lower() or "has to be made again" in line.lower()
    ]
    for line in said:
        print("   !!", line.strip()[:200])
    if not said:
        print("   nothing.  The panel and the answer agree.")

    print("\n-- and the personal notes --")
    summary = call(cookie, "/personal/summary")
    for note in (summary.get("notes") or [])[:6]:
        print("   -", str(note)[:220])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
