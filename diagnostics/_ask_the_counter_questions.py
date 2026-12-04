"""What PUPA does with a pushback, and with a request for the whole list.

The student read the list of what matters, said "that's wrong", and was
answered with the refusal that says the question is outside what this
assistant is for.  This asks the live service the way the page asks it
-- the commands first, and the chat for everything else -- and prints
what came back.

Usage:
    python diagnostics/_ask_the_counter_questions.py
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


def post(path: str, payload: dict, session: str) -> dict:
    request = urllib.request.Request(
        BASE + path,
        data=json.dumps(payload).encode("utf-8"),
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Cookie": f"campus_pu_session={session}",
        },
    )
    with urllib.request.urlopen(request, timeout=600) as response:
        return json.loads(response.read().decode("utf-8", "replace"))


def get(path: str, session: str) -> dict:
    request = urllib.request.Request(
        BASE + path, headers={"Cookie": f"campus_pu_session={session}"}
    )
    with urllib.request.urlopen(request, timeout=300) as response:
        return json.loads(response.read().decode("utf-8", "replace"))


def chat(question: str, session: str, session_id: str) -> dict:
    """The chat door, and the answer that came back from it."""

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


def run(question: str, session: str, session_id: str) -> tuple[str, str]:
    """The way the page asks: the commands first, the chat for the rest."""

    answer = post(
        "/api/commands/run",
        {"text": question, "question": question, "session_id": session_id},
        session,
    )
    if answer.get("matched"):
        return str(answer.get("text") or ""), f"command:{answer.get('command')}"
    answer = chat(question, session, session_id)
    return str(answer.get("answer") or ""), "chat"


def show(question: str, text: str, how: str) -> None:
    print("=" * 74)
    print("Q:", question, f"  [{how}]")
    print("-" * 74)
    print(text if len(text) < 2400 else text[:2400] + "\n... (cut)")


def main() -> int:
    session = session_cookie()

    text, how = run("What matters right now?", session, "diag-counter")
    show("What matters right now?", text, how)

    text, how = run("that's wrong", session, "diag-counter")
    show("that's wrong", text, how)

    text, how = run("show all", session, "diag-showall")
    show("show all", text, how)

    text, how = run("what have I missed?", session, "diag-missed")
    show("what have I missed?", text, how)

    print("=" * 74)
    print("THE NOTICES")
    print("-" * 74)
    for notice in (get("/api/commands/notices", session) or {}).get("notices") or []:
        print(json.dumps(notice, ensure_ascii=False)[:300])

    print("=" * 74)
    print("THE PANEL ITEMS")
    print("-" * 74)
    panel = get("/api/pupa/panel", session) or {}
    for item in (panel.get("important") or [])[:5]:
        print(json.dumps(item, ensure_ascii=False)[:260])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
