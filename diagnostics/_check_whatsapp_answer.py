"""Can the assistant answer from the student's WhatsApp messages?

The pipeline exists -- a question that names a group reaches the
linked phone's messages -- but the pipeline is not the same thing as an
answer.  This asks the **running service** the way a student would and
reads back what it said and where it said it from.

The session is made through the account store of the live install, the
same way the sign-in makes one; no password is typed into a page and
no secret is printed.

It also asks the topic reader which questions reach WhatsApp, because
the question is the door: a question that never mentions a group is a
question the university documents answer.
"""

from __future__ import annotations

import json
import pathlib
import sys
import urllib.error
import urllib.request

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
BASE = "http://127.0.0.1:8077"

sys.path.insert(0, str(INSTALL))

QUESTIONS = [
    "what was said in the group?",
    "any new message in the CSE group?",
    "what did they say in the batch group?",
    "any new messages?",
    "what is in my inbox?",
    "what did they say about the assignment?",
    "who is in my WhatsApp groups?",
]


def session_for_the_real_account() -> str:
    """A session token for the student's own account.

    The account store is the same object the service uses, so this is
    the same thing the sign-in does -- it starts a session and gives
    back the token.  No credential is read and none is printed.
    """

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
    users = store.list_users()
    user = None
    for candidate in users:
        if candidate.connectors or candidate.email:
            user = candidate
            break
    if user is None:
        raise SystemExit("there is no account to test with")
    token = store.start_session(user)
    store.close()
    return token


def ask(token: str, question: str) -> dict:
    """Ask the running service, the way the page does.

    The chat endpoint answers with a stream of events, so the events
    are read and the last one -- the finished answer -- is picked out.
    """

    request = urllib.request.Request(
        BASE + "/chat",
        data=json.dumps({"question": question, "session_id": "whatsapp-check"}).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Cookie": f"campus_pu_session={token}",
        },
    )
    with urllib.request.urlopen(request, timeout=180) as response:
        raw = response.read().decode("utf-8", "replace")
    answer: dict = {}
    sources: list = []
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
        if event == "meta":
            sources = payload.get("sources") or []
        elif event in ("done", "answer", "final"):
            answer = payload.get("answer") if isinstance(payload.get("answer"), dict) else payload
    answer.setdefault("sources", sources)
    return answer


def main() -> int:
    from campus_pu.personal import detect_topics, _is_personal

    print("== which questions reach WhatsApp ==")
    for question in QUESTIONS:
        topics = detect_topics(question)
        personal = _is_personal(question)
        reaches = "whatsapp" in topics
        print(f"  {question!r}")
        print(f"      personal={personal} topics={topics} reaches_whatsapp={reaches}")

    print()
    print("== what the service answers ==")
    token = session_for_the_real_account()
    for question in QUESTIONS[:4]:
        try:
            answer = ask(token, question)
        except urllib.error.HTTPError as error:  # noqa: PERF203
            print(f"  {question!r} -> HTTP {error.code}")
            continue
        text = str(answer.get("answer") or "")[:220].replace("\n", " ")
        sources = answer.get("sources") or []
        origins = sorted({str(item.get("origin") or "") for item in sources})
        print(f"  {question!r}")
        print(f"      answer: {text}")
        print(f"      sources: {len(sources)} {origins}")
        if "WhatsApp" not in origins:
            print("      -- this one did NOT come from WhatsApp")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
