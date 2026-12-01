"""Does the syllabus question now find the teacher's own post?

"What is my exam syllabus" came back as the record's own *"the exam
page of your SIMS could not be read"* while "csc final exam syllabus"
came back with the whole of the teacher's post about that very
syllabus.  The passages in front of the model were **the same** in
both cases, so the difference was downstream: the model was never
asked a second time for a question the student's own record answers,
and the fallback that quoted a passage chose by counting words.

This asks the live service the student's own questions, as the signed
in student, and says which of the two answers each one got.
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

QUESTIONS = [
    "what is my exam syllabus",
    "my exam syllabus",
    "csc final exam syllabus",
    "CSE437 final exam syllabus",
    "my CSC 403 result",
    "my CSE403 result",
]

#: The teacher's own post about the syllabus -- the answer the student
#: is asking for.  It says "Final Exam Syllabus" or "Final Exam
#: Suggestion", in the teacher's own words.
THE_POST = "Final Exam"
#: The record's own note that the SIMS exam page could not be read --
#: the note that is *not* the answer.
THE_NOTE = "could not be read"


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
        data=json.dumps(
            {"question": question, "session_id": "syllabus-check"}
        ).encode("utf-8"),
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
    failures: list[str] = []
    for question in QUESTIONS:
        started = time.perf_counter()
        try:
            answer = ask(token, question)
        except Exception as error:  # noqa: BLE001 - the check reports, it does not crash
            took = time.perf_counter() - started
            print()
            print("=" * 70)
            print(question)
            print(f"   no answer after {took:.1f}s: {type(error).__name__}: {error}")
            failures.append(f"{question!r} did not come back")
            continue
        took = time.perf_counter() - started
        text = str(answer.get("answer") or answer.get("text") or "")
        print()
        print("=" * 70)
        print(question, f"({took:.1f}s)")
        print(text[:900])
        if THE_POST in text:
            print("   -> the teacher's own post")
        elif THE_NOTE in text:
            print("   -> the record's own note (not the answer)")
        else:
            print("   -> neither")

        if "syllabus" in question.lower():
            if THE_POST not in text:
                failures.append(f"{question!r} did not find the teacher's post")
            if "holds no result" in text:
                failures.append(f"{question!r} said the record holds nothing")
        if "403" in question:
            if "CSE403" not in text.upper():
                failures.append(f"{question!r} did not find CSE403")
            if "holds no result for csc403" in text.lower():
                failures.append(f"{question!r} said the record holds no CSC403")

    print()
    if failures:
        for line in failures:
            print("FAILED:", line)
        return 1
    print("VERDICT: the syllabus is found, and the note is not mistaken for it.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
