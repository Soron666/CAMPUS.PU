"""Does "Give reply in English" give the last answer in English?

The student typed it into CAMPUS.PU and was answered with *"I could
not find that in the Presidency University documents I have"* -- the
one answer that helps nobody.

So this asks a Bangla question, and then asks for the same answer in
English, and says what each of them came back in.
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

BANGLA_QUESTION = "আমার পরবর্তী পরীক্ষা কবে?"
REPLAY = "Give reply in English"

#: The scripts a reply can be in.
BANGLA = "bangla"


def in_bangla(text: str) -> bool:
    """Is this text written in Bangla?"""

    return any("\u0980" <= ch <= "\u09ff" for ch in text)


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


def ask(token: str, question: str, session_id: str) -> dict:
    request = urllib.request.Request(
        BASE + "/chat",
        data=json.dumps(
            {"question": question, "session_id": session_id}
        ).encode("utf-8"),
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
        if event == "meta":
            answer["sources"] = payload.get("sources") or []
        elif event in ("answer", "done"):
            body = payload.get("answer")
            answer = body if isinstance(body, dict) else payload
            answer.setdefault("sources", [])
        elif event == "error":
            answer["error"] = payload
    return answer


def main() -> int:
    from campus_pu.util import ensure_ascii_stream

    ensure_ascii_stream()
    token = session_for_the_real_account()
    failures: list[str] = []

    first = ask(token, BANGLA_QUESTION, "replay-check")
    first_text = str(first.get("answer") or first.get("text") or "")
    print("=" * 70)
    print(BANGLA_QUESTION)
    print(first_text[:600])
    print("   -> in Bangla:", in_bangla(first_text))
    if not in_bangla(first_text):
        failures.append("the Bangla question was not answered in Bangla")
    for source in first.get("sources") or []:
        print("   source:", str(source.get("label")), "|", str(source.get("document"))[:60])

    started = time.perf_counter()
    second = ask(token, REPLAY, "replay-check")
    took = time.perf_counter() - started
    second_text = str(second.get("answer") or second.get("text") or "")
    print("=" * 70)
    print(REPLAY, f"({took:.1f}s)")
    print(second_text[:600])
    print("   -> in Bangla:", in_bangla(second_text))
    print("   -> refused:", second.get("refused"))
    for warning in second.get("warnings") or []:
        print("   warning:", str(warning)[:200])
    for note in second.get("personal_notes") or []:
        print("   note:", str(note)[:200])
    for source in second.get("sources") or []:
        print("   source:", str(source.get("label")), "|", str(source.get("document"))[:60])
    if in_bangla(second_text):
        failures.append("the replay came back in Bangla")
    if "could not find that in the Presidency University" in second_text:
        failures.append("the replay was refused with the corpus refusal")
    if not second_text.strip():
        failures.append("the replay came back empty")

    print()
    if failures:
        for line in failures:
            print("FAILED:", line)
        return 1
    print("VERDICT: the last answer is given again in the language asked for.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
