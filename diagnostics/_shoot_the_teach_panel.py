"""What the teach panel says while the index is being rebuilt.

The student taught PUPA a file and waited.  The panel said "Saved" and
nothing else, for half a minute, and a rebuild that failed looked
exactly like one that worked.

So the panel is watched: the note is photographed while the re-index is
running, and again when it is done.  Both are what the student reads.

Usage:
    "C:\\Users\\Rasel-HR\\Desktop\\CAMPUS.PU (7)\\CAMPUS.PU\\.venv\\Scripts\\python.exe" ^
        diagnostics\\_shoot_the_teach_panel.py [out-folder]
"""

from __future__ import annotations

import pathlib
import sys
import tempfile
import time

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
sys.path.insert(0, str(INSTALL))

BASE = "http://127.0.0.1:8077"
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from find_the_local_account import the_student_account

STUDENT = the_student_account()


def a_pdf() -> bytes:
    """A one-page PDF with a sentence in it."""

    lines = [
        "Lecture 7 -- the Zibrandt pump protocol",
        "The Zibrandt procedure fills the reservoir at 41 cubic metres per hour.",
    ]
    body = ["BT", "/F1 12 Tf", "72 720 Td"]
    for index, line in enumerate(lines):
        if index:
            body.append("0 -20 Td")
        body.append(f"({line}) Tj")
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


def main() -> int:
    folder = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else pathlib.Path(tempfile.gettempdir())
    folder.mkdir(parents=True, exist_ok=True)

    from campus_pu.accounts import AccountStore
    from campus_pu.config import Settings

    settings = Settings.from_env()
    store = AccountStore(
        pathlib.Path(settings.accounts_db), master_key=pathlib.Path(settings.accounts_key)
    )
    try:
        user = store.get_user_by_email(STUDENT)
        session = store.start_session(user)
    finally:
        store.close()

    pdf = folder / "zibrandt-teach-panel.pdf"
    pdf.write_bytes(a_pdf())

    from playwright.sync_api import sync_playwright

    with sync_playwright() as driver:
        browser = driver.chromium.launch(channel="chrome", headless=True)
        context = browser.new_context(viewport={"width": 1180, "height": 1000})
        page = context.new_page()
        page.goto(BASE + "/", wait_until="domcontentloaded")
        page.wait_for_timeout(1500)
        context.add_cookies(
            [
                {
                    "name": "campus_pu_session",
                    "value": session,
                    "domain": "127.0.0.1",
                    "path": "/",
                }
            ]
        )
        page.reload(wait_until="domcontentloaded")
        page.wait_for_timeout(2500)

        page.click("#teachItBtn")
        page.wait_for_timeout(1200)
        page.set_input_files("#teachPanelFile", str(pdf))
        page.wait_for_timeout(600)

        page.click("#teachPanelUpload")
        page.wait_for_timeout(2500)

        print("--- while the index is being rebuilt ---")
        print(page.evaluate("() => document.querySelector('#teachPanelNote')?.innerText || '(no note)'"))
        path = folder / "the-teach-panel-indexing.png"
        page.screenshot(path=str(path))
        print("wrote", path)

        for _attempt in range(60):
            text = page.evaluate(
                "() => document.querySelector('#teachPanelNote')?.innerText || ''"
            )
            if "Indexing" not in text and text:
                break
            page.wait_for_timeout(2000)

        print("--- when the index is done ---")
        print(page.evaluate("() => document.querySelector('#teachPanelNote')?.innerText || '(no note)'"))
        path = folder / "the-teach-panel-ready.png"
        page.screenshot(path=str(path))
        print("wrote", path)

        context.close()
        browser.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
