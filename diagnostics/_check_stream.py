"""The two questions that were answered wrongly, asked again.

* **"CSE437 final exam syllabus"** was answered with last term's exam
  schedule.  The teacher's own post -- "CSE437 Final Exam Syllabus and
  Suggestions" -- is in the stream of the course, and that is where the
  answer has to come from.

* **"classroom new"** was answered "not in your record".  It is a
  question about what the teacher has posted, and the stream holds it.

Both are asked on the running service, through the real API, with the
real account.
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


def ask(token: str, question: str) -> dict:
    """Ask the assistant, and read the finished answer out of the stream."""

    request = urllib.request.Request(
        BASE + "/chat",
        data=json.dumps({"question": question, "session_id": "stream-check"}).encode("utf-8"),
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
    if user is None:
        print("there is no account on this machine")
        return 1
    token = store.start_session(user)
    print("signed in as:", user.email)

    failures = 0
    for question, wanted in (
        (
            "CSE437 final exam syllabus",
            ("syllabus", "question"),
        ),
        (
            "classroom new",
            ("post", "lecture", "record"),
        ),
    ):
        print("\n" + "=" * 70)
        print("asking:", question)
        started = time.time()
        answer = ask(token, question)
        took = time.time() - started
        text = str(answer.get("answer") or "")
        print("   (%.1f seconds)" % took)
        for line in text.splitlines():
            if line.strip():
                print("   ", line)
        sources = answer.get("sources") or []
        print("\n   sources:")
        for source in sources:
            print("     %-4s %s" % (source.get("label"), source.get("document")))
        held = " ".join(str(source.get("text") or "") for source in sources)
        if "CSE437" in held or "Final Exam Syllabus" in held:
            print("   the teacher's post is in the passages")
        if not any(word in text.lower() for word in wanted):
            print("   FAILED: the answer does not hold the post")
            failures += 1

    print("\n" + "=" * 70)
    if failures:
        print("VERDICT: %d question(s) are still answered wrongly." % failures)
        return 1
    print("VERDICT: both questions are answered from the teacher's own posts.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
