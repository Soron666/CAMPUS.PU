"""The class links, end to end, on the running service.

A teacher posts a link in a message.  The link is found, it is kept
with the student's record, PUPA announces it **once** and the
announcement carries the address -- and asking for the link afterwards
gives the link.

The account used here is the throwaway one the checks sign up; it is
taken off the machine again afterwards.
"""

from __future__ import annotations

import json
import pathlib
import sys
import urllib.request

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
BASE = "http://127.0.0.1:8077"

sys.path.insert(0, str(INSTALL))

SHEET = "https://docs.google.com/spreadsheets/d/1AbCdEfGhIjK/edit"
MEET = "https://meet.google.com/abc-defg-hij"


def call(path: str, token: str, body=None, method: str | None = None):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    request = urllib.request.Request(
        BASE + path,
        data=data,
        headers={"Content-Type": "application/json", "Cookie": f"campus_pu_session={token}"},
        method=method,
    )
    with urllib.request.urlopen(request, timeout=180) as response:
        return json.loads(response.read().decode("utf-8", "replace"))


def ask(token: str, question: str) -> str:
    """Ask the assistant, and read the answer out of the stream.

    The chat endpoint streams: the answer arrives in pieces, and the
    last one carries the whole of it.
    """

    request = urllib.request.Request(
        BASE + "/chat",
        data=json.dumps({"question": question, "session_id": "class-link-check"}).encode("utf-8"),
        headers={"Content-Type": "application/json", "Cookie": f"campus_pu_session={token}"},
    )
    with urllib.request.urlopen(request, timeout=300) as response:
        raw = response.read().decode("utf-8", "replace")
    text = ""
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
            if isinstance(body, dict):
                text = str(body.get("answer") or body.get("text") or "")
            else:
                text = str(body or "")
        elif event == "error":
            text = "ERROR: " + str(payload)
    return text


def main() -> int:
    from campus_pu import class_links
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
        if one.email == "campus.pu.check@gmail.com":
            user = one
    if user is None:
        print("the throwaway account is not there; run a check first")
        return 1
    token = store.start_session(user)

    # A message from a teacher, with a class sheet and a class meeting.
    message = {
        "text": f"Class sheet {SHEET} and the meeting {MEET}",
        "group": "CSE403 -- Section 17",
        "from": "Dr. Rahman",
        "id": "wamid.THEFIRST",
        "timestamp": "2026-11-30T09:12:00",
    }
    links = class_links.keep([], class_links.links_in(message))
    store.set_record(
        user,
        "whatsapp",
        {"messages": [message], "class_links": links, "_fetched_at": __import__("time").time()},
    )
    # The announcements that have already been made are remembered, so
    # the record of them is cleared first: a link is said once, and this
    # check wants to hear it said.
    store.set_record(user, "pupa_activity", {"counts": {}, "important": [], "class_links": []})
    print("the links found:", [item["url"] for item in links])

    announcements = call("/api/pupa/announcements", token)
    said = [item for item in announcements.get("announcements", []) if item.get("kind") == "class_link"]
    print("\nPUPA says:")
    for item in said:
        print("   ", item.get("title"), "->", item.get("url"))
    if not said:
        print("FAILED: no class link was announced")
        return 1
    if not said[0].get("url"):
        print("FAILED: the announcement carries no address, so it cannot be clicked")
        return 1

    # The same one again: it is said once and once only.
    again = call("/api/pupa/announcements", token)
    said_again = [item for item in again.get("announcements", []) if item.get("kind") == "class_link"]
    print("\nsaid again?", bool(said_again), "(it should be False)")
    if said_again:
        print("FAILED: the same link was announced twice")
        return 1

    # And the student can ask for it afterwards.
    text = ask(token, "what was the class sheet link?")
    print("\nthe answer:")
    for line in text.splitlines():
        if line.strip():
            print("   ", line)
    if SHEET not in text:
        print("FAILED: the answer does not hold the address")
        return 1

    print("\nVERDICT: the link is found, announced once, clickable, and given when asked for.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
