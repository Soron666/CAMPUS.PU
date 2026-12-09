"""A picture of the phone card, as the student sees it.

The student sent a picture of the panel, so the answer to that is a
picture of the panel.  This signs in as the student, opens the account
panel, finds the "Your phone" card and photographs it.

Usage:
    python diagnostics/_shoot_the_phone_card.py [out-folder]
"""

from __future__ import annotations

import pathlib
import sys
import tempfile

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
        context = browser.new_context(viewport={"width": 1180, "height": 1400})
        page = context.new_page()
        page.goto(BASE + "/", wait_until="domcontentloaded")
        page.wait_for_timeout(2500)

        # The cookie the service gave the browser.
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

        # The account panel, and the phone card in it.
        opened = page.evaluate(
            """() => {
                const buttons = Array.from(document.querySelectorAll('button, a'));
                const panel = buttons.find(function (node) {
                    return /account|your account|profile/i.test(node.textContent || '');
                });
                if (panel) { panel.click(); return panel.textContent.trim(); }
                return '';
            }"""
        )
        print("the panel button:", opened or "(not found)")
        page.wait_for_timeout(1500)

        card = page.evaluate(
            """() => {
                const cards = Array.from(document.querySelectorAll('.connector'));
                const phone = cards.find(function (node) {
                    return /your phone/i.test(node.textContent || '');
                });
                if (!phone) return '';
                phone.scrollIntoView({ block: 'center' });
                return phone.textContent.slice(0, 200);
            }"""
        )
        print("the card says:", card or "(not found)")
        page.wait_for_timeout(800)

        shot = page.query_selector(".connector:has-text('Your phone')")
        if shot is not None:
            shot.screenshot(path=str(folder / "the-phone-card.png"))
            print("wrote", folder / "the-phone-card.png")
        else:
            page.screenshot(path=str(folder / "the-phone-card.png"), full_page=True)
            print("wrote the whole page:", folder / "the-phone-card.png")

        context.close()
        browser.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
