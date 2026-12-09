"""Ask the live service a list of questions and print the answers.

The student asked for the record of things that are already past --
"my completed assignments", "my mid exam schedule", "suggestions for
the mid exam", "my results" -- and for the truth about work they have
handed in.  This asks each question the way the student would type it
and prints what came back, so that what is wrong is seen rather than
guessed at.

Usage:
    python diagnostics/_ask_several.py "my completed assignments" "my results"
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
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from find_the_local_account import the_student_account

STUDENT = the_student_account()

QUESTIONS = [
    "CSE403.17 i have turned in",
    "my completed assignments",
    "my mid exam schedule",
    "mid exam suggestions",
    "my results",
]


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


def ask(question: str, session: str) -> dict:
    body = json.dumps({"question": question}).encode("utf-8")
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
                final = payload.get("answer") if isinstance(payload.get("answer"), dict) else payload
    return final


def main() -> int:
    questions = sys.argv[1:] or QUESTIONS
    session = session_cookie()
    for question in questions:
        answer = ask(question, session)
        text = str(answer.get("answer") or "")
        print("=" * 74)
        print("Q:", question)
        print("-" * 74)
        print(text)
        for key in ("tag", "command", "refusal", "sources"):
            if answer.get(key):
                value = answer[key]
                if key == "sources":
                    value = f"{len(value)} source(s)"
                print(f"[{key}] {value}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
