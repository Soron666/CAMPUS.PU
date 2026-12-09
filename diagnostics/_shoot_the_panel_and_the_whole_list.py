"""What do the panel and the whole list look like to the student?

The student judges PUPA by eye, so this signs in as them, opens the
panel, photographs it -- so that the "open it" links are seen and not
only read about -- and then asks for the whole of the list and
photographs that too.

Usage:
    python diagnostics/_shoot_the_panel_and_the_whole_list.py [out-folder]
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
    print("signed in as", STUDENT)

    from playwright.sync_api import sync_playwright

    with sync_playwright() as driver:
        browser = driver.chromium.launch(channel="chrome", headless=True)
        context = browser.new_context(viewport={"width": 1180, "height": 1400})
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
        page.wait_for_timeout(3000)

        # The panel: "What matters right now", and the way into each item.
        page.click("#pupaBtn")
        page.wait_for_timeout(4000)
        path = folder / "the-panel.png"
        page.screenshot(path=str(path), full_page=False)
        print("wrote", path)

        links = page.evaluate(
            """() => {
                const nodes = Array.from(document.querySelectorAll('.pupa-panel .pupa-link'));
                return nodes.map(function (node) {
                    return node.innerText + ' -> ' + node.getAttribute('href');
                }).join('\\n');
            }"""
        )
        print("--- the links in the panel ---")
        print(links or "(none)")

        # And the whole of the list, asked for the way the student asks.
        page.keyboard.press("Escape")
        page.wait_for_timeout(500)
        page.fill("#input", "show all")
        page.press("#input", "Enter")
        page.wait_for_timeout(8000)
        path = folder / "the-whole-list.png"
        page.screenshot(path=str(path), full_page=False)
        print("wrote", path)

        text = page.evaluate(
            """() => {
                const bubbles = Array.from(document.querySelectorAll('.bubble, .msg, .message'));
                return bubbles.length ? bubbles[bubbles.length - 1].innerText : '(no bubble found)';
            }"""
        )
        print("--- the reply ---")
        print(text[:1800])

        context.close()
        browser.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
