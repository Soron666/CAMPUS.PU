"""What the live service says when Google wants the password again.

The session on this machine has gone stale, and Google asks for the
password before it will show the classroom.  The answer must therefore
be three things and not two:

  * it must not crash -- no ``PersonalResolver``, no traceback;
  * it must say that Google **is** connected (it is) and that the
    session is what needs making afresh (it is);
  * it must name the one thing the student can do about it.

It must not say "Google Classroom is not connected": it is connected.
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
        data=json.dumps({"question": question, "session_id": "google-check-2"}).encode("utf-8"),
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
    ):
        answer = ask(token, question)
        text = str(answer.get("answer") or answer.get("text") or "")
        print()
        print("=" * 74)
        print(question)
        print(text[:900])
        if "PersonalResolver" in text or "Traceback" in text:
            failures.append(f"{question!r} still carries the crash")
        if "not connected" in text.lower() and "Google" in text:
            failures.append(f"{question!r} says Google is not connected")
        if "Sign in again" not in text:
            failures.append(f"{question!r} does not name the one thing to do")
    print()
    if failures:
        for line in failures:
            print("FAILED:", line)
        return 1
    print("VERDICT: no crash, the truth about the session, and the one step to take.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
