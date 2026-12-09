"""What does the service say, exactly, when the student asks about exams?

The student asked "which exam is next" and got a passage quoted back
with the words "The model did not answer, so the passage it chose as
the answer is quoted instead."  That is a fallback, and a fallback
means the model was asked and did not produce an answer that passed
the gate.

This asks the live service the same questions and prints every event
of the stream, so that the reason is visible rather than guessed at.

Usage:
    python diagnostics/_ask_the_live_service.py "which exam is next"
"""

from __future__ import annotations

import json
import os
import pathlib
import sys
import time
import urllib.request

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
sys.path.insert(0, str(INSTALL))

BASE = "http://127.0.0.1:8077"
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from find_the_local_account import the_student_account

STUDENT = the_student_account()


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


def ask(question: str, session: str, chat: str) -> None:
    print("=" * 70)
    print("Q:", question, "| conversation:", chat)
    print("=" * 70)
    body = json.dumps({"question": question, "session_id": chat}).encode("utf-8")
    request = urllib.request.Request(
        BASE + "/chat",
        data=body,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Cookie": f"campus_pu_session={session}",
        },
    )
    with urllib.request.urlopen(request, timeout=300) as response:
        event = None
        for raw in response:
            line = raw.decode("utf-8", "replace").rstrip("\n")
            if line.startswith("event: "):
                event = line[7:]
                continue
            if not line.startswith("data: "):
                continue
            payload = line[6:]
            try:
                data = json.loads(payload)
            except json.JSONDecodeError:
                print(f"  [{event}] {payload[:200]}")
                continue
            if event == "meta":
                print("  [meta] sources:", len(data.get("sources") or []))
                for source in (data.get("sources") or [])[:12]:
                    print("    ", source.get("label"), "|", source.get("document"))
                    snippet = str(source.get("snippet") or "")
                    print("        ", snippet[:700].replace("\n", " "))
                for key in data:
                    if key not in ("sources",):
                        print(f"        {key}:", json.dumps(data[key])[:300])
            elif event == "token":
                print("  [token]", data.get("text", "") if isinstance(data, dict) else data)
            else:
                print(f"  [{event}]", json.dumps(data, ensure_ascii=False, indent=2)[:8000])
    print()


def main() -> int:
    questions = sys.argv[1:] or [
        "which exam is next",
        "exam schedule",
        "what exam do i have from 4th december",
    ]
    session = session_cookie()
    # Each question gets its own conversation unless the question says
    # otherwise, so that the first turn of a conversation can be told
    # apart from the second.
    chat = os.environ.get("CAMPUS_PU_DIAG_CHAT", "")
    for index, question in enumerate(questions):
        if not chat:
            chat = f"diag-{int(time.time())}-{index}"
        ask(question, session, chat)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
