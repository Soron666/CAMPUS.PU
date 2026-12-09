"""What the student sees: the follow-up, and the chips the model wrote.

The student asked "when is next semester starting" and then "when?",
and PUPA refused the second one.  This signs in as them, types both,
and photographs the thread -- so that the answer to "when?" is seen and
not only read about.  It also photographs the chips under the box,
which the model writes from the student's own record.

Usage:
    python diagnostics/_shoot_the_follow_up_and_the_chips.py [out-folder]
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

    from playwright.sync_api import sync_playwright

    with sync_playwright() as driver:
        browser = driver.chromium.launch(channel="chrome", headless=True)
        context = browser.new_context(viewport={"width": 1180, "height": 1200})
        page = context.new_page()
        page.goto(BASE + "/", wait_until="domcontentloaded")
        page.wait_for_timeout(2000)
        page.context.add_cookies(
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
        page.wait_for_timeout(4000)

        # A new chat, so that the thread holds only these two questions.
        page.click(".new-chat, #newChat, button:has-text('New chat')")
        page.wait_for_timeout(1500)

        for question in ("when is next semester starting", "when?"):
            page.fill("#input", question)
            page.press("#input", "Enter")
            # The answer has to be finished before the next question is
            # typed: the page ignores a question while it is busy.
            for _ in range(40):
                page.wait_for_timeout(2000)
                done = page.evaluate(
                    """() => {
                        const thread = document.querySelector('#thread');
                        if (!thread) return false;
                        return thread.innerText.indexOf('Ask again') >= 0;
                    }"""
                )
                if done:
                    break
            page.wait_for_timeout(2000)

        path = folder / "the-follow-up.png"
        page.screenshot(path=str(path), full_page=False)
        print("wrote", path)

        text = page.evaluate(
            """() => {
                const thread = document.querySelector('#thread') || document.body;
                return thread.innerText;
            }"""
        )
        print("--- the thread ---")
        print(text[-2000:])

        # The chips under the box, which the model writes.
        path = folder / "the-chips.png"
        element = page.query_selector("#composer") or page.query_selector(".composer")
        if element is not None:
            element.scroll_into_view_if_needed()
            page.wait_for_timeout(600)
            element.screenshot(path=str(path))
            print("wrote", path)
        else:
            print("the composer was not found")

        context.close()
        browser.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
