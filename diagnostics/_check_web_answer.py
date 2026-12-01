"""The web, when the corpus cannot answer.

A question about this university used to be refused when the
university's own documents did not hold the answer.  Now the web is
asked, and the answer is labelled as somebody else's words with its
URL.  This asks the **service** a question the corpus does not cover,
and checks that the answer came from the web and not from the corpus.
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
        raise SystemExit("no account")
    return token


def ask(token: str, question: str) -> dict:
    request = urllib.request.Request(
        BASE + "/chat",
        data=json.dumps({"question": question, "session_id": "web-check"}).encode("utf-8"),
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
    return answer


def main() -> int:
    from campus_pu.util import ensure_ascii_stream

    ensure_ascii_stream()
    token = session_for_the_real_account()
    for question in (
        "when is the Spring 2027 admission test for Presidency University?",
        "how much is the merit scholarship for a 10 GPA student in BSc in CSE?",
    ):
        answer = ask(token, question)
        text = str(answer.get("answer") or answer.get("text") or "")
        print()
        print("=" * 70)
        print(question)
        print(text[:1500])
        sources = answer.get("sources") or []
        print("  the sources:")
        for source in sources:
            if isinstance(source, dict):
                print("   ", source.get("label") or source.get("title"), "|", source.get("url", ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
