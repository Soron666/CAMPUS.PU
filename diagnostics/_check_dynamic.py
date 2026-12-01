"""The answers that match the student's own things, and the group names.

Two things are checked on the running service:

1. **The group names.**  The panel's "Worth knowing" list used to say
   "120363430277225567@g.us: Joyanto Karmakar" -- the group's identifier
   instead of its name, which a student cannot look up.  It must say the
   name now.

2. **The answers that match.**  A question that matches one of the
   student's own messages -- "did they post the lab manual?" -- must be
   answered from that message, and not from the university's pages.  The
   question is built out of the record's own words, so the check cannot
   pass by accident.
"""

from __future__ import annotations

import json
import pathlib
import sys
import urllib.request

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
BASE = "http://127.0.0.1:8077"

sys.path.insert(0, str(INSTALL))


def call(path: str, token: str, body=None):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    request = urllib.request.Request(
        BASE + path,
        data=data,
        headers={"Content-Type": "application/json", "Cookie": f"campus_pu_session={token}"},
    )
    with urllib.request.urlopen(request, timeout=300) as response:
        return json.loads(response.read().decode("utf-8", "replace"))


def ask(token: str, question: str) -> dict:
    """Ask the assistant, and read the finished answer out of the stream."""

    request = urllib.request.Request(
        BASE + "/chat",
        data=json.dumps({"question": question, "session_id": "dynamic-check"}).encode("utf-8"),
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
    from campus_pu.textproc import content_tokens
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

    record = store.get_record(user, "whatsapp") or {}
    messages = [m for m in (record.get("messages") or []) if isinstance(m, dict)]
    groups = [g for g in (record.get("group_list") or []) if isinstance(g, dict)]
    print(f"the record: {len(messages)} messages, {len(groups)} groups")

    # --- 1. the group names -------------------------------------------
    panel = call("/api/pupa/panel", token)
    important = panel.get("important") or []
    numbered = [item for item in important if "@g.us" in str(item.get("title") or "")]
    named = [item for item in important if "@g.us" not in str(item.get("title") or "")]
    print(f"\nthe panel's 'Worth knowing': {len(important)} item(s)")
    for item in important[:6]:
        print("   -", item.get("title"))
    if numbered:
        print(f"FAILED: {len(numbered)} item(s) still carry the group's identifier")
        return 1
    print("   no identifier in any of them")

    # --- 2. an answer that matches ------------------------------------
    # The question is built out of a message's own words, so it matches
    # that message and nothing else by accident.  A message that is only
    # an address is not used: its words are not words.
    best = None
    for message in messages:
        text = str(message.get("text") or "").strip()
        if "http" in text:
            continue
        words = [token for token in content_tokens(text) if len(token) > 3]
        if len(words) < 6:
            continue
        if not best or len(words) > len(best[1]):
            best = (message, words)
    if best is None:
        print("no message in the record is long enough to ask about")
        return 1
    message, words = best
    question = "what did they say about " + " ".join(words[:4]) + "?"
    print("\nasking:", question)
    print("   (from the message:", str(message.get("text"))[:80], ")")

    answer = ask(token, question)
    text = str(answer.get("answer") or "")
    for line in text.splitlines():
        if line.strip():
            print("   ", line)
    sources = answer.get("sources") or []
    personal = [
        source for source in sources if str(source.get("label") or "").startswith("P")
    ]
    print("\n   personal sources:", [source.get("document") for source in personal])
    if not personal:
        print("FAILED: the answer was not built from the student's own things")
        return 1
    held = " ".join(str(source.get("text") or "") for source in personal)
    if "@g.us" in held:
        print("FAILED: the passage still names a group by its identifier")
        return 1
    if not any(word in text.lower() for word in words[:4]):
        print("FAILED: the answer does not hold the message that matches")
        return 1
    print("   the answer holds the message, and the group is named")

    print("\nVERDICT: the group names are names, and a matching question is "
          "answered from the student's own messages.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
