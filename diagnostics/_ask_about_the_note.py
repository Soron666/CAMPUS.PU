"""Does the reply say the same thing twice?

The reply the student reads showed the sentence

    The exam page of your SIMS could not be read (nothing was found there).

once under the answer and once more inside the "Your connections" box.
This asks the live service the same question and prints the answer and
the notes beside each other, so that the repetition is seen rather than
guessed at.

Usage:
    python diagnostics/_ask_about_the_note.py ["which exam is next"]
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
STUDENT = "241337037@student.presidency.edu.bd"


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
    with urllib.request.urlopen(request, timeout=300) as response:
        event = ""
        for raw in response:
            line = raw.decode("utf-8", "replace").rstrip("\n")
            if line.startswith("event: "):
                event = line[7:]
                continue
            if not line.startswith("data: "):
                continue
            if event == "done":
                try:
                    final = json.loads(line[6:])
                except json.JSONDecodeError:
                    pass
    return final


def main() -> int:
    question = sys.argv[1] if len(sys.argv) > 1 else "which exam is next"
    session = session_cookie()
    answer = ask(question, session)

    text = str(answer.get("answer") or "")
    notes = [str(n) for n in (answer.get("personal_notes") or [])]

    print("=" * 70)
    print("Q:", question)
    print("=" * 70)
    print("--- the answer ---")
    print(text)
    print("--- the notes ---")
    for note in notes:
        print(" *", note)
        print("   said in the answer? ", note in text)

    # The whole point of the check: the same sentence in two places is
    # one sentence too many for the student.
    twice = [note for note in notes if note and note in text]
    print("---")
    print("notes repeated in the answer:", len(twice))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
