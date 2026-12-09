"""Does the student get an answer now, and every time?

The question is asked again and again through the live service, signed
in as the student, and every answer is printed with the number of
sources it came from -- because the fault was not that the answer was
wrong but that it was a wall of passages quoted out, from six sources
at once, for a question about one assignment.

A question that must not change is asked too: "what have I missed?"
is a question about the same classroom, and the rule that made the
coursework answerable must not have moved it.

    C:\\Python314\\python.exe diagnostics\\_verify_the_answer_is_an_answer.py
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

THE_QUESTION = (
    "What do I need to include in the Assignment on Pathao's Web "
    "Technologies for 263 CSE403.17 Internet and Web Technologies?"
)
THE_OTHER = "what have I missed?"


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
    request = urllib.request.Request(
        BASE + "/ask",
        data=json.dumps({"question": question}).encode("utf-8"),
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Cookie": f"campus_pu_session={session}",
        },
    )
    with urllib.request.urlopen(request, timeout=300) as response:
        return json.loads(response.read().decode("utf-8"))


def show(label: str, answer: dict) -> None:
    print("=" * 72)
    print("##", label)
    print("=" * 72)
    print("sources:", len(answer.get("sources") or []))
    for warning in answer.get("warnings") or []:
        print("warning:", warning)
    print((answer.get("answer") or "")[:1400])
    print()


def main() -> int:
    session = session_cookie()
    for attempt in range(1, 6):
        answer = ask(THE_QUESTION, session)
        show(f"the Pathao question, attempt {attempt}", answer)
    show("the question that must not change", ask(THE_OTHER, session))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
