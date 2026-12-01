"""What the model is given for a question, and what it says back.

Prints the passages and the model's own words, so that a refusal can be
read rather than guessed at.
"""

from __future__ import annotations

import json
import pathlib
import sys
import urllib.request

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
BASE = "http://127.0.0.1:8077"

sys.path.insert(0, str(INSTALL))


def ask(token: str, question: str) -> dict:
    request = urllib.request.Request(
        BASE + "/chat",
        data=json.dumps({"question": question, "session_id": "passage-check"}).encode("utf-8"),
        headers={"Content-Type": "application/json", "Cookie": f"campus_pu_session={token}"},
    )
    with urllib.request.urlopen(request, timeout=900) as response:
        raw = response.read().decode("utf-8", "replace")
    done: dict = {}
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
        if event == "done":
            done = dict(payload.get("answer") or {})
    return done


def main() -> int:
    from campus_pu.accounts import AccountStore
    from campus_pu.config import Settings
    from campus_pu.util import ensure_ascii_stream

    ensure_ascii_stream()
    # The accounts live in one place on the machine now, and the running
    # service reads that place -- so the session is started **there**, or
    # the service is asked as a stranger.
    settings = Settings.from_env()
    store = AccountStore(
        pathlib.Path(settings.accounts_db),
        master_key=pathlib.Path(settings.accounts_key),
    )
    user = None
    for one in store.list_users():
        user = one
    token = store.start_session(user)

    question = sys.argv[1] if len(sys.argv) > 1 else "classroom new"
    answer = ask(token, question)
    print("question:", question)
    print("\n--- the answer ---")
    print(answer.get("answer"))
    print("\nrefused:", answer.get("refused"), "| reason:", answer.get("refusal_reason"))
    print("confidence:", answer.get("confidence"), "| personal:", answer.get("personal"))
    print("warnings:", answer.get("warnings"))
    citations = answer.get("citations") or {}
    print("citations:", json.dumps(citations, indent=1)[:1200])
    print("\n--- the passages ---")
    for source in answer.get("sources") or []:
        print("\n[%s] %s" % (source.get("label"), source.get("document")))
        print(str(source.get("snippet") or source.get("text") or "")[:1200])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
