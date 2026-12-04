"""What the model wrote for this student's own line.

The offers beside the box used to be matched by rules.  Now the model
writes them, from the student's own record and the line they wrote, and
the line is said back to them.  This asks the live service and prints
what came back.

Usage:
    python diagnostics/_ask_the_offers_the_model_wrote.py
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
STUDENT = "241000001@student.presidency.edu.bd"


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


def ask(path: str, payload: dict | None, session: str) -> dict:
    if payload is None:
        request = urllib.request.Request(
            BASE + path, headers={"Cookie": f"campus_pu_session={session}"}
        )
    else:
        request = urllib.request.Request(
            BASE + path,
            data=json.dumps(payload).encode("utf-8"),
            method="POST",
            headers={
                "Content-Type": "application/json",
                "Cookie": f"campus_pu_session={session}",
            },
        )
    with urllib.request.urlopen(request, timeout=120) as response:
        return json.loads(response.read().decode("utf-8", "replace"))


def main() -> int:
    session = session_cookie()

    lines = sys.argv[1:] or ["how much is due", "what is my cgp", "hw is my cgp"]
    for line in lines:
        print("=" * 74)
        print(f'THE RECOMMENDATION FOR "{line}"')
        print("-" * 74)
        data = ask("/api/suggest", {"text": line}, session)
        print("suggestion:", data.get("suggestion"))
        for item in data.get("alternatives") or []:
            print(
                "  -",
                item.get("title"),
                "|",
                item.get("phrase"),
                "|",
                item.get("reason"),
            )
        print()

    print("=" * 74)
    print('THE LIVE STRIP FOR "what is my cgp"')
    print("-" * 74)
    data = ask("/api/suggest", {"text": "what is my cgp", "live": True}, session)
    print("suggestion:", data.get("suggestion"))
    for item in data.get("alternatives") or []:
        print("  -", item.get("title"), "|", item.get("phrase"))

    print()
    print("=" * 74)
    print("THE CHIPS")
    print("-" * 74)
    data = ask("/api/suggestions", None, session)
    for chip in data.get("chips") or []:
        print("  -", chip.get("title"), "|", chip.get("sub"), "|", chip.get("question"))
    print()
    print("--- the raw chips ---")
    print(json.dumps((data.get("chips") or [])[:4], ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
