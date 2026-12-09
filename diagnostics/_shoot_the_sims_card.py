"""What does the SIMS card say, and what does the Test now button do?

The student judges the connections by eye, so the card is opened and
photographed, and the button is pressed and the card photographed
again.  A card that says "connected" and nothing else is a card that
cannot be told apart from one whose record is empty.

Usage:
    "C:\\Users\\Rasel-HR\\Desktop\\CAMPUS.PU (7)\\CAMPUS.PU\\.venv\\Scripts\\python.exe" ^
        diagnostics\\_shoot_the_sims_card.py [out-folder]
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
        page.wait_for_timeout(1500)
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
        page.wait_for_timeout(2500)

        # The account drawer, where the connections are.
        page.click("#accountBtn")
        page.wait_for_timeout(2500)

        card = page.evaluate(
            """() => {
                const cards = Array.from(document.querySelectorAll('.connector'));
                const card = cards.find(function (one) {
                    return (one.innerText || '').indexOf('SIMS') >= 0;
                });
                return card ? card.innerText : '(no SIMS card)';
            }"""
        )
        print("--- the SIMS card ---")
        print(card)

        path = folder / "the-sims-card.png"
        page.screenshot(path=str(path), full_page=False)
        print("wrote", path)

        # And the button that reads the record now.
        pressed = page.evaluate(
            """() => {
                const cards = Array.from(document.querySelectorAll('.connector'));
                const card = cards.find(function (one) {
                    return (one.innerText || '').indexOf('SIMS') >= 0;
                });
                if (!card) return false;
                const button = Array.from(card.querySelectorAll('button'))
                    .find(function (one) {
                        return (one.innerText || '').indexOf('Test now') >= 0;
                    });
                if (!button) return false;
                button.click();
                return true;
            }"""
        )
        print("pressed Test now:", pressed)
        page.wait_for_timeout(25000)

        card = page.evaluate(
            """() => {
                const cards = Array.from(document.querySelectorAll('.connector'));
                const card = cards.find(function (one) {
                    return (one.innerText || '').indexOf('SIMS') >= 0;
                });
                return card ? card.innerText : '(no SIMS card)';
            }"""
        )
        print("--- the SIMS card after the test ---")
        print(card)

        path = folder / "the-sims-card-after-the-test.png"
        page.screenshot(path=str(path), full_page=False)
        print("wrote", path)

        context.close()
        browser.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
