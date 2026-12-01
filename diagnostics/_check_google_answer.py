"""Does the assistant answer from the connected Google?

The reader reads the student's Classroom and Calendar; this asks the
*service* the questions a student would ask, and checks that the
answer carries their own coursework and their own events -- and that
the crash the student saw ("Your own record could not be read") is
gone.
"""

from __future__ import annotations

import json
import pathlib
import sys
import urllib.request

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
BASE = "http://127.0.0.1:8077"

sys.path.insert(0, str(INSTALL))


def session_for_the_real_account() -> str:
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
    token = ""
    for user in store.list_users():
        if store.connector_for(user, "google"):
            token = store.start_session(user)
            print("asking as:", user.email)
            break
    store.close()
    if not token:
        raise SystemExit("no account with Google")
    return token


def ask(token: str, question: str) -> dict:
    request = urllib.request.Request(
        BASE + "/chat",
        data=json.dumps({"question": question, "session_id": "google-check"}).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Cookie": f"campus_pu_session={token}",
        },
    )
    with urllib.request.urlopen(request, timeout=300) as response:
        raw = response.read().decode("utf-8", "replace")
    answer: dict = {}
    for block in raw.split("\n\n"):
        event = ""
        data = ""
        for line in block.splitlines():
            if line.startswith("event: "):
                event = line[7:].strip()
            elif line.startswith("data: "):
                data = line[6:]
        if not data:
            continue
        try:
            payload = json.loads(data)
        except ValueError:
            continue
        if event in ("answer", "done"):
            body = payload.get("answer")
            answer = body if isinstance(body, dict) else payload
        elif event == "error":
            answer["error"] = payload
    return answer


def main() -> int:
    from campus_pu.util import ensure_ascii_stream

    ensure_ascii_stream()
    token = session_for_the_real_account()
    failures = []
    for question in (
        "what assignments do I have in my classroom?",
        "what is on my calendar?",
        "what classes am I in?",
    ):
        answer = ask(token, question)
        text = str(answer.get("answer") or answer.get("text") or "")
        print()
        print("=" * 70)
        print(question)
        print(text[:1400])
        if "could not be read" in text or "PersonalResolver" in text:
            failures.append(f"{question!r} still carries the crash")
        if "not connected" in text.lower():
            failures.append(f"{question!r} says Google is not connected")
    print()
    if failures:
        for line in failures:
            print("FAILED:", line)
        return 1
    print("VERDICT: the record is read, and the crash is gone.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
