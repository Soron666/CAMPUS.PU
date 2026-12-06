"""Is the taught document found by a question that does not name it?

The upload worked: the document was the first source and the answer
quoted it.  But that question used the document's own words -- "the
Zibrandt protocol".  A student asks about the thing, not about the
file: "how fast does the reservoir fill?".  If the document is not
there for that question, the student was taught a PDF and PUPA cannot
use it.

So the document is asked for in its own words and in other words, and
both are reported.

    "C:\\Users\\Rasel-HR\\Desktop\\CAMPUS.PU (7)\\CAMPUS.PU\\.venv\\Scripts\\python.exe" ^
        diagnostics\\_is_the_taught_document_found.py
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

THE_QUESTIONS = [
    "What does the Zibrandt protocol fill the reservoir at?",
    "How fast does the reservoir fill, and what should I write about it?",
    "What did the teacher say about pumping water into the reservoir?",
]


def session_cookie() -> str:
    from campus_pu.accounts import AccountStore
    from campus_pu.config import Settings

    settings = Settings.from_env()
    store = AccountStore(
        pathlib.Path(settings.accounts_db), master_key=pathlib.Path(settings.accounts_key)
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


def main() -> int:
    session = session_cookie()
    for question in THE_QUESTIONS:
        reply = ask(question, session)
        print("=" * 72)
        print("##", question)
        print("=" * 72)
        for index, source in enumerate(reply.get("sources") or [], start=1):
            print(f" {index}. {source.get('document')} | {source.get('section')}")
        print()
        print(reply.get("answer"))
        print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
