"""Why did the Pathao answer quote the passages instead of answering?

The question is asked through the live service, signed in as the
student, and everything the answer says about itself is printed: who
answered it (the model or the extractive fallback), what the model was
given, and what it gave back.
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
STUDENT = "241000001@student.presidency.edu.bd"

QUESTION = (
    "What do I need to include in the Assignment on Pathao's Web "
    "Technologies for 263 CSE403.17 Internet and Web Technologies?"
)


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


def main() -> None:
    session = session_cookie()
    request = urllib.request.Request(
        BASE + "/ask",
        data=json.dumps({"question": QUESTION}).encode("utf-8"),
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Cookie": f"campus_pu_session={session}",
        },
    )
    with urllib.request.urlopen(request, timeout=300) as response:
        answer = json.loads(response.read().decode("utf-8"))

    print("== keys ==")
    print(sorted(answer.keys()))
    print()
    for key in ("provider", "model", "refused", "refusal_reason", "confidence"):
        print(f"{key}: {answer.get(key)!r}")
    print()
    print("== warnings ==")
    for warning in answer.get("warnings") or []:
        print(" -", warning)
    print()
    print("== error ==")
    print(answer.get("error"))
    print()
    print("== sources ==")
    for source in answer.get("sources") or []:
        print(
            f" - {source.get('label')} | {source.get('title')} | "
            f"{source.get('document')} | {str(source.get('snippet') or '')[:200]!r}"
        )
    print()
    print("== answer (first 3000) ==")
    print((answer.get("answer") or "")[:3000])


if __name__ == "__main__":
    main()
