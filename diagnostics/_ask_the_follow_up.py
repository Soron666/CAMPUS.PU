"""What PUPA does with a question that points at the answer before it.

The student asked "when is next semester starting" and was told
"Spring 2027", and then asked "when?" -- and was answered with the
refusal that says the question is outside what PUPA is here for.

This asks the live service the way the student would type it, and
prints what came back.

Usage:
    python diagnostics/_ask_the_follow_up.py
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


def chat(question: str, session: str, session_id: str) -> dict:
    body = json.dumps({"question": question, "session_id": session_id}).encode("utf-8")
    request = urllib.request.Request(
        BASE + "/chat",
        data=body,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Cookie": f"campus_pu_session={session}",
        },
    )
    final: dict = {}
    with urllib.request.urlopen(request, timeout=600) as response:
        event = ""
        for raw in response:
            line = raw.decode("utf-8", "replace").rstrip("\n")
            if line.startswith("event: "):
                event = line[7:]
                continue
            if not line.startswith("data: ") or event != "done":
                continue
            try:
                payload = json.loads(line[6:])
            except json.JSONDecodeError:
                continue
            if isinstance(payload, dict):
                final = (
                    payload.get("answer")
                    if isinstance(payload.get("answer"), dict)
                    else payload
                )
    return final


def main() -> int:
    session = session_cookie()

    for question in ("when is next semester starting", "when?"):
        answer = chat(question, session, "diag-followup")
        print("=" * 74)
        print("Q:", question)
        print("-" * 74)
        print(str(answer.get("answer") or "")[:1400])
        print("[refused]", answer.get("refused"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
