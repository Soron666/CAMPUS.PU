"""Are the lectures gone, and is the correction heard?

"What assignments do I have?" came back with fifteen things, twelve of
them lectures.  Then "this are lectures not assignment" was refused with
"I could not find that in the Presidency University documents I have".

Three ways in, all of them the student:

* the **command** -- what the page does when the line is one of the
  things PUPA can do;
* the **ordinary question** -- the model's own reading of the classroom;
* the **correction** -- the student saying the answer was wrong.

The lectures must be gone from all three, and the correction must not
be refused.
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

FIRST = "What assignments do I have?"
CORRECTION = "this are lectures not assignment"

#: The things that are not work to be handed in.
LECTURES = ("Lecture Slide", "Course Outline", "Class recording")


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


def post(path: str, payload: dict, token: str) -> dict:
    request = urllib.request.Request(
        BASE + path,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Cookie": f"campus_pu_session={token}",
        },
    )
    with urllib.request.urlopen(request, timeout=600) as response:
        return json.loads(response.read().decode("utf-8", "replace"))


def ask(token: str, question: str, session_id: str) -> dict:
    request = urllib.request.Request(
        BASE + "/chat",
        data=json.dumps({"question": question, "session_id": session_id}).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Cookie": f"campus_pu_session={token}",
        },
    )
    with urllib.request.urlopen(request, timeout=600) as response:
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

    def look(label: str, text: str, refused: bool = False) -> None:
        print()
        print("=" * 70)
        print(label)
        print(text[:1200])
        print("   -> refused:", refused)
        for lecture in LECTURES:
            if lecture in text:
                failures.append(f"{label} still lists {lecture!r}")
        if "could not find that in the Presidency University" in text:
            failures.append(f"{label} was refused with the corpus refusal")
        if not text.strip():
            failures.append(f"{label} came back empty")

    # 1. The command -- what the page does with the line.
    started = time.perf_counter()
    data = post("/api/commands/run", {"text": FIRST, "session_id": "assignments-check"}, token)
    took = time.perf_counter() - started
    look(f"the command: {FIRST} ({took:.1f}s)", str(data.get("text") or ""))

    # 2. The ordinary question -- the model's own reading.
    started = time.perf_counter()
    answer = ask(token, FIRST, "assignments-check-2")
    took = time.perf_counter() - started
    look(
        f"the question: {FIRST} ({took:.1f}s)",
        str(answer.get("answer") or answer.get("text") or ""),
        bool(answer.get("refused")),
    )

    # 3. The correction -- the student saying the answer was wrong.
    started = time.perf_counter()
    answer = ask(token, CORRECTION, "assignments-check-2")
    took = time.perf_counter() - started
    look(
        f"the correction: {CORRECTION} ({took:.1f}s)",
        str(answer.get("answer") or answer.get("text") or ""),
        bool(answer.get("refused")),
    )

    print()
    if failures:
        for line in failures:
            print("FAILED:", line)
        return 1
    print("VERDICT: the lectures are gone, and the correction is heard.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
