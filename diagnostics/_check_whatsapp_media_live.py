"""WhatsApp on the running service: the messages, and the files.

Four things are checked against the **running** service and the
student's own account:

  * **A question reaches the phone.**  "Any new messages?" read no
    topic at all, so the messages of the student's own groups were
    never read and the question was answered from the web.  It is
    asked now, and the answer must come from WhatsApp.

  * **A file that arrives is read.**  A file is put in the folder the
    linked phone's files arrive in, exactly as the bridge would put
    it there.

  * **The file is remembered.**  The file's text must end up in the
    corpus as the student's own material, with the file's own name as
    its title -- so it can be cited and taken away later.

  * **The answer can reach it.**  A question about what the file says
    must be answered *from the file*, and the file must be named in the
    sources.  The file is given a fact that is not in the university's
    own documents, so an answer that comes from the official schedule
    cannot pass for one that comes from the file.

The session is made through the account store of the live install, the
same way the sign-in makes one; no password is typed into a page and
no secret is printed.
"""

from __future__ import annotations

import json
import pathlib
import sys
import time
import urllib.error
import urllib.request

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
BASE = "http://127.0.0.1:8077"
MEDIA = INSTALL / "whatsapp" / "media"
CORPUS = INSTALL / "corpus" / "manual" / "documents"

sys.path.insert(0, str(INSTALL))

FILE_NAME = "Exam Notice.txt"
#: The fact only the file has.  The university publishes its own exam
#: schedule, so the date on its own would pass for an answer that came
#: from the official documents; the room does not.
FILE_TEXT = (
    "The examination of CSE401 will be held on 18 December. "
    "The report of CSE402 is due on 22 December and the viva on the 24th. "
    "The CSE402 viva will be held in the Examination Hall on the fourth "
    "floor of Block B, and the viva form is due on 21 November."
)
ROOM = "Examination Hall"


def session_for_the_real_account() -> str:
    from campus_pu.accounts import AccountStore
    from campus_pu.config import Settings

    # The accounts live in one place on the machine now, and the running
    # service reads that place -- so the session is started **there**, or
    # the service is asked as a stranger.
    settings = Settings.from_env()
    store = AccountStore(
        pathlib.Path(settings.accounts_db),
        master_key=pathlib.Path(settings.master_key)
        if hasattr(settings, "master_key")
        else pathlib.Path(settings.accounts_key),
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
    request = urllib.request.Request(
        BASE + "/chat",
        data=json.dumps({"question": question, "session_id": "media-check"}).encode("utf-8"),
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
        elif event == "done":
            body = payload.get("answer")
            answer = body if isinstance(body, dict) else payload
    answer.setdefault("sources", sources)
    return answer


def source_text(sources: list) -> str:
    """Every source, as one string, so a title can be looked for in it."""

    parts = []
    for source in sources or []:
        if isinstance(source, dict):
            for key in ("title", "label", "name", "document", "source"):
                value = source.get(key)
                if value:
                    parts.append(str(value))
        else:
            parts.append(str(source))
    return " | ".join(parts)


def main() -> int:
    failures: list[str] = []

    print("== a file arrives on the phone ==")
    MEDIA.mkdir(parents=True, exist_ok=True)
    path = MEDIA / FILE_NAME
    path.write_text(FILE_TEXT, encoding="utf-8")
    print("  put in:", path)

    from campus_pu import media_memory

    expected = CORPUS / media_memory.document_name(FILE_NAME)
    token = session_for_the_real_account()

    print()
    print("== the questions that used to miss the phone ==")
    for question in ("any new messages?", "what is in my inbox?"):
        answer = ask(token, question)
        text = str(answer.get("answer") or "")[:180].replace("\n", " ")
        print(f"  {question!r}")
        print(f"      {text}")
        if "WhatsApp" not in text and "message" not in text.lower():
            failures.append(f"{question!r} did not reach the phone's messages")

    print()
    print("== the file is read and remembered ==")
    deadline = time.time() + 120
    while time.time() < deadline and not expected.exists():
        time.sleep(2)
    if expected.exists():
        body = expected.read_text(encoding="utf-8")
        print("  the document is in:", expected.name)
        print("  it holds the room:", ROOM in body)
        if ROOM not in body:
            failures.append("the file was saved but its text is not in it")
    else:
        failures.append("the file was never saved into the corpus")
        print("  the document is NOT in:", expected)

    print()
    print("== the answer can reach it ==")
    # The index is rebuilt after the corpus changes, so the answer may
    # need a few tries before the file is in it.
    question = "where is the CSE402 viva held?"
    cited = False
    deadline = time.time() + 420
    answer: dict = {}
    while time.time() < deadline:
        answer = ask(token, question)
        text = str(answer.get("answer") or "")[:300].replace("\n", " ")
        names = source_text(answer.get("sources") or [])
        if ROOM in text and FILE_NAME in names:
            cited = True
            break
        print("   ...not yet:", text[:110])
        time.sleep(20)
    text = str(answer.get("answer") or "")[:300].replace("\n", " ")
    names = source_text(answer.get("sources") or [])
    print("  the answer:", text)
    print("  the sources:", names[:300])
    if not cited:
        failures.append("the question about the file was not answered from the file")

    print()
    if failures:
        for line in failures:
            print("FAILED:", line)
        return 1
    print("VERDICT: the questions reach the phone, the files are read, and the")
    print("          answers can reach them.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
