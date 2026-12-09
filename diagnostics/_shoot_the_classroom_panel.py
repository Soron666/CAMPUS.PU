"""What the account panel looks like with a classroom on it.

The student asked for several student accounts on one machine, and the
panel is where they are added, listed and switched between -- so the
panel is photographed, because the student judges it by eye.

Usage:
    python diagnostics/_shoot_the_classroom_panel.py [out-folder]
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

        page.evaluate(
            """() => {
                const buttons = Array.from(document.querySelectorAll('button, a'));
                const panel = buttons.find(function (node) {
                    const text = (node.textContent || '').trim();
                    return text && text.length < 40 && /account|student|profile/i.test(text);
                });
                if (panel) panel.click();
            }"""
        )
        page.wait_for_timeout(2500)

        path = folder / "the-classroom-panel.png"
        page.screenshot(path=str(path), full_page=False)
        print("wrote", path)

        text = page.evaluate(
            """() => {
                const drawer = document.querySelector('.drawer, #drawer, .drawer-body');
                return drawer ? drawer.innerText : '(no drawer found)';
            }"""
        )
        print("--- the panel ---")
        print(text[:2500])
        context.close()
        browser.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
