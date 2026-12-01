"""What PUPA scraped, kept, and used again -- on the running service.

A question the university's own documents do not answer is looked up on the
open web.  The page is kept with the account, the answer says which page
it came from, and the next time the same question comes that **same** page
is read again instead of the web being searched a second time.  The student
can also ask what was looked up, and get the list with the addresses.

The account used here is the student's own, and the pages it remembers are
the ones this check looks up.  Nothing is written to the corpus.
"""

from __future__ import annotations

import json
import pathlib
import sys
import urllib.request

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
BASE = "http://127.0.0.1:8077"

sys.path.insert(0, str(INSTALL))

#: The questions the check asks.  Each one is about this university and
#: about something the university's own documents do not publish, so the
#: corpus cannot answer it and the web is the door that is left.
QUESTIONS = (
    "what is the scholarship application deadline for the spring semester?",
    "what is the deadline for the semester fee waiver at Presidency University?",
    "how many days late is a library fine at Presidency University?",
)

#: The words that say a page was read before rather than just now.
REMEMBERED = "page I looked up before"


def call(path: str, token: str, body=None, method: str | None = None):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    request = urllib.request.Request(
        BASE + path,
        data=data,
        headers={"Content-Type": "application/json", "Cookie": f"campus_pu_session={token}"},
        method=method,
    )
    with urllib.request.urlopen(request, timeout=300) as response:
        return json.loads(response.read().decode("utf-8", "replace"))


def ask(token: str, question: str) -> dict:
    """Ask the assistant, and read the finished answer out of the stream.

    The chat endpoint streams: the sources arrive first, and the last
    event carries the whole of the answer with them.
    """

    request = urllib.request.Request(
        BASE + "/chat",
        data=json.dumps({"question": question, "session_id": "web-memory-check"}).encode("utf-8"),
        headers={"Content-Type": "application/json", "Cookie": f"campus_pu_session={token}"},
    )
    with urllib.request.urlopen(request, timeout=600) as response:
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

    # The check starts with a clean memory, so that what it finds is what
    # it looked up and not what was there before.
    store.set_record(user, "web_notes", {"notes": []})

    answer: dict = {}
    question = ""
    for candidate in QUESTIONS:
        print("\nasking:", candidate)
        answer = ask(token, candidate)
        external = [
            source
            for source in (answer.get("sources") or [])
            if isinstance(source, dict) and source.get("authority") == "external"
        ]
        print("   external sources:", [source.get("url") for source in external])
        if external:
            question = candidate
            break
        print("   the corpus answered that one; trying the next")
    if not question:
        print("FAILED: no question reached the web")
        return 1

    print("\nthe answer:")
    for line in str(answer.get("answer") or "").splitlines():
        if line.strip():
            print("   ", line)

    # The page is kept with the account.
    stored = store.get_record(user, "web_notes") or {}
    notes = stored.get("notes") or []
    print("\nthe pages kept:", [note.get("url") for note in notes])
    if not notes:
        print("FAILED: the page was not kept")
        return 1

    # The same question again: the same page, and the student is told.
    print("\nasking the same question again:")
    again = ask(token, question)
    text = str(again.get("answer") or "")
    for line in text.splitlines():
        if line.strip():
            print("   ", line)
    if not again.get("web_remembered"):
        print("FAILED: the second answer was not built from the page that was kept")
        return 1
    if REMEMBERED not in text:
        print("FAILED: the second answer does not say the page was read before")
        return 1

    # And the student can ask what was looked up.
    listed = call("/api/commands/run", token, {"text": "what did you look up?"})
    print("\nwhat she looked up:")
    for line in str(listed.get("text") or "").splitlines():
        if line.strip():
            print("   ", line)
    if not listed.get("matched"):
        print("FAILED: the command did not match")
        return 1
    if "http" not in str(listed.get("text") or ""):
        print("FAILED: the list carries no address")
        return 1

    print("\nVERDICT: the page was looked up, kept, used again, and can be listed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
