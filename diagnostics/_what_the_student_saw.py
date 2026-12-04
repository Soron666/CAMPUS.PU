"""What was on the screen when the student said "That's wrong"?

The student was looking at PUPA's "What matters right now?" and answered
"that's wrong", and PUPA answered with the off-topic refusal.  So this
prints the three things that decide why:

* the conversations the account holds -- what the last turn was, and
  whether there was one at all;
* the shape of the classroom record -- the fields a piece of work holds,
  so a link can be found for the notices;
* the shape of the phone record -- the fields a message and a group hold.

Usage:
    python diagnostics/_what_the_student_saw.py
"""

from __future__ import annotations

import json
import pathlib
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
sys.path.insert(0, str(INSTALL))


def main() -> int:
    from campus_pu.accounts import AccountStore
    from campus_pu.config import Settings

    settings = Settings.from_env()
    store = AccountStore(
        pathlib.Path(settings.accounts_db), master_key=pathlib.Path(settings.accounts_key)
    )
    user = store.get_user_by_email("241000001@student.presidency.edu.bd")

    print("=" * 74)
    print("CONVERSATIONS")
    for chat in store.list_conversations(user):
        print("-", json.dumps(chat, ensure_ascii=False)[:200])
        stored = store.get_conversation(user, chat.get("id") or "")
        turns = (stored or {}).get("turns") or []
        for turn in turns[-4:]:
            print(
                "    Q:",
                str(turn.get("question"))[:90],
                "| refused:",
                turn.get("refused"),
            )
            print("    A:", " ".join(str(turn.get("answer") or "").split())[:160])

    print()
    print("=" * 74)
    print("CLASSROOM RECORD")
    record = store.get_record(user, "classroom") or {}
    print("record keys:", sorted(record.keys()))
    courses = record.get("courses") or []
    print("courses:", len(courses))
    for course in courses[:3]:
        print("-" * 60)
        print("course keys:", sorted(course.keys()))
        print("course:", json.dumps({k: v for k, v in course.items() if k != "assignments"}, ensure_ascii=False)[:500])
        for work in (course.get("assignments") or [])[:3]:
            print("  work keys:", sorted(work.keys()))
            print("  work:", json.dumps(work, ensure_ascii=False)[:400])

    print()
    print("=" * 74)
    print("PHONE RECORD")
    phone = store.get_record(user, "whatsapp") or {}
    print("record keys:", sorted(phone.keys()))
    for group in (phone.get("groups") or [])[:4]:
        print("group:", json.dumps(group, ensure_ascii=False)[:300])
    for message in (phone.get("messages") or [])[:4]:
        print("message:", json.dumps(message, ensure_ascii=False)[:400])
    for item in (phone.get("media") or [])[:6]:
        print("media:", json.dumps(item, ensure_ascii=False)[:300])
    for item in (phone.get("class_links") or [])[:4]:
        print("class link:", json.dumps(item, ensure_ascii=False)[:300])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
