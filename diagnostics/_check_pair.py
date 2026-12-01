"""The browser's sequence, asked again, with the error shown.

The browser asks two questions in one conversation and the second one
failed in the browser while the same pair asked through the API worked.
So the pair is asked here, in one session, and every warning is printed
-- the error text is in the warning, not in the answer.
"""

from __future__ import annotations

import json
import pathlib
import sys
import time
import urllib.request

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
BASE = "http://127.0.0.1:8077"

sys.path.insert(0, str(INSTALL))


def ask(token: str, session: str, question: str) -> dict:
    request = urllib.request.Request(
        BASE + "/chat",
        data=json.dumps({"question": question, "session_id": session}).encode("utf-8"),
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
    session = "pair-check"
    for question in ("CSE437 final exam syllabus", "classroom new"):
        started = time.time()
        answer = ask(token, session, question)
        print("\n" + "=" * 70)
        print("%s   (%.1f seconds)" % (question, time.time() - started))
        print("answer:", str(answer.get("answer") or "")[:400])
        for warning in answer.get("warnings") or []:
            print("WARNING:", warning)
        print("refused:", answer.get("refused"), "| reason:", answer.get("refusal_reason"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
