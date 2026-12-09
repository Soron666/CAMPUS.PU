"""Upload a PDF, then ask about it.

The claim under test: that teaching PUPA a document makes it able to
answer a question about it.  So the whole road is walked -- the file
goes up, the index is rebuilt in the background, the state of that
rebuild is watched, and then a question is asked about what was in the
file.

Everything the student would see is printed: the state of the re-index
at every step, the sources the answer came from, and the answer.

Usage:
    "C:\\Users\\Rasel-HR\\Desktop\\CAMPUS.PU (7)\\CAMPUS.PU\\.venv\\Scripts\\python.exe" ^
        diagnostics\\_teach_a_pdf_and_ask_about_it.py
"""

from __future__ import annotations

import json
import pathlib
import sys
import tempfile
import time
import urllib.request
import uuid

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
sys.path.insert(0, str(INSTALL))

BASE = "http://127.0.0.1:8077"
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from find_the_local_account import the_student_account

STUDENT = the_student_account()

#: What the PDF says.  The words are unusual on purpose: if the answer
#: quotes this sentence, the document really was reached.
THE_TEXT = [
    "Lecture 7 -- the Zibrandt pump protocol",
    "The Zibrandt procedure fills the reservoir at 41 cubic metres per hour.",
    "A student who asks about the Zibrandt protocol should answer with the",
    "figure 41 cubic metres per hour, and with the name of the lecture.",
]


def a_pdf(lines: list[str]) -> bytes:
    """A one-page PDF with the given lines on it."""

    body = ["BT", "/F1 12 Tf", "72 720 Td"]
    for index, line in enumerate(lines):
        if index:
            body.append("0 -20 Td")
        escaped = line.replace("\\", r"\\").replace("(", r"\(").replace(")", r"\)")
        body.append(f"({escaped}) Tj")
    body.append("ET")
    stream = "\n".join(body).encode("latin-1")

    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]

    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, payload in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n".encode() + payload + b"\nendobj\n"
    start = len(out)
    out += f"xref\n0 {len(objects) + 1}\n".encode()
    out += b"0000000000 65535 f \n"
    for offset in offsets:
        out += f"{offset:010d} 00000 n \n".encode()
    out += (
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{start}\n%%EOF\n"
    ).encode()
    return bytes(out)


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


def get_json(path: str, session: str) -> dict:
    request = urllib.request.Request(
        BASE + path, headers={"Cookie": f"campus_pu_session={session}"}
    )
    with urllib.request.urlopen(request, timeout=120) as response:
        return json.loads(response.read().decode("utf-8"))


def post_json(path: str, payload: dict, session: str) -> dict:
    request = urllib.request.Request(
        BASE + path,
        data=json.dumps(payload).encode("utf-8"),
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Cookie": f"campus_pu_session={session}",
        },
    )
    with urllib.request.urlopen(request, timeout=300) as response:
        return json.loads(response.read().decode("utf-8"))


def upload(pdf: bytes, filename: str, session: str) -> dict:
    """The file goes up the way the browser sends it."""

    boundary = uuid.uuid4().hex
    body = bytearray()
    body += f"--{boundary}\r\n".encode()
    body += (
        f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'
    ).encode()
    body += b"Content-Type: application/pdf\r\n\r\n"
    body += pdf
    body += f"\r\n--{boundary}--\r\n".encode()
    request = urllib.request.Request(
        BASE + "/knowledge/upload",
        data=bytes(body),
        method="POST",
        headers={
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "Cookie": f"campus_pu_session={session}",
        },
    )
    with urllib.request.urlopen(request, timeout=300) as response:
        return json.loads(response.read().decode("utf-8"))


def main() -> int:
    session = session_cookie()
    folder = pathlib.Path(tempfile.mkdtemp())
    name = "zibrandt-lecture.pdf"
    path = folder / name
    path.write_bytes(a_pdf(THE_TEXT))
    print("wrote", path, path.stat().st_size, "bytes")

    print()
    print("== the upload ==")
    answer = upload(path.read_bytes(), name, session)
    print(json.dumps(answer, indent=2)[:1200])

    print()
    print("== the state of the re-index ==")
    for attempt in range(1, 61):
        knowledge = get_json("/knowledge", session)
        reindex = knowledge.get("reindex") or {}
        print(
            f"  {attempt}: running={reindex.get('running')} "
            f"error={reindex.get('error')!r}"
        )
        if not reindex.get("running"):
            break
        time.sleep(2)

    print()
    print("== the question ==")
    reply = post_json(
        "/ask",
        {
            "question": "What does the Zibrandt protocol fill the reservoir at, "
            "and which lecture is it from?"
        },
        session,
    )
    print("sources:")
    for source in reply.get("sources") or []:
        print(f" - {source.get('label')} | {source.get('document')} | {source.get('section')}")
    print()
    print("answer:")
    print(reply.get("answer"))
    print()
    print("warnings:")
    for warning in reply.get("warnings") or []:
        print(" -", warning)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
