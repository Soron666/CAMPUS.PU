"""What does the reply look like to the student?

The student judges the answer by eye, so this asks the live service the
question the student asked -- "my marks 403" -- and photographs the
reply as it is drawn.

Usage:
    python diagnostics/_shoot_the_marks_reply.py [out-folder]
"""

from __future__ import annotations

import pathlib
import sys
import tempfile

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
sys.path.insert(0, str(INSTALL))

BASE = "http://127.0.0.1:8077"
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from find_the_local_account import the_student_account

STUDENT = the_student_account()
QUESTION = "my marks 403"


def main() -> int:
    folder = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else pathlib.Path(tempfile.gettempdir())
    folder.mkdir(parents=True, exist_ok=True)

    from campus_pu.accounts import AccountStore
    from campus_pu.config import Settings

    settings = Settings.from_env()
    store = AccountStore(
        pathlib.Path(settings.accounts_db),
        master_key=pathlib.Path(settings.accounts_key),
    )
    try:
        user = store.get_user_by_email(STUDENT)
        session = store.start_session(user)
    finally:
        store.close()
    print("signed in as", STUDENT)

    from playwright.sync_api import sync_playwright

    with sync_playwright() as driver:
        browser = driver.chromium.launch(channel="chrome", headless=True)
        context = browser.new_context(viewport={"width": 1180, "height": 1500})
        page = context.new_page()
        page.goto(BASE + "/", wait_until="domcontentloaded")
        page.wait_for_timeout(2000)
        page.context.add_cookies(
            [{
                "name": "campus_pu_session",
                "value": session,
                "domain": "127.0.0.1",
                "path": "/",
            }]
        )
        page.reload(wait_until="domcontentloaded")
        page.wait_for_timeout(3000)

        # A new chat first: a conversation that still holds an old,
        # wrong answer can hold the new one back.
        page.evaluate(
            """() => {
                const buttons = Array.from(document.querySelectorAll('button, a'));
                const fresh = buttons.find(function (node) {
                    return /new chat/i.test(node.textContent || '');
                });
                if (fresh) fresh.click();
            }"""
        )
        page.wait_for_timeout(1500)

        # What the browser actually sends is worth seeing: the question
        # the panel asks is not always the question the student typed.
        page.on(
            "request",
            lambda request: print(
                "  -> ", request.method, request.url.replace(BASE, ""),
                (request.post_data or "")[:400],
            )
            if "/chat" in request.url or "commands" in request.url
            else None,
        )

        page.fill("#input", QUESTION)
        page.press("#input", "Enter")
        page.wait_for_timeout(30000)

        path = folder / "the-marks-reply.png"
        page.screenshot(path=str(path), full_page=False)
        print("wrote", path)

        # And the text of the reply, so that what the student reads can
        # be checked as well as seen.
        text = page.evaluate(
            """() => {
                const bubbles = Array.from(document.querySelectorAll('.bubble, .msg, .message'));
                return bubbles.length ? bubbles[bubbles.length - 1].innerText : '(no bubble found)';
            }"""
        )
        print("--- the reply ---")
        print(text)
        print("--- the warnings ---")
        warnings = page.evaluate(
            """() => {
                const notes = Array.from(document.querySelectorAll('.note, .warn, .warning'));
                return notes.map(function (node) { return node.innerText; }).join('\\n');
            }"""
        )
        print(warnings)
        context.close()
        browser.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
