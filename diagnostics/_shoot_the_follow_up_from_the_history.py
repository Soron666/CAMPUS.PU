"""The follow-up, as the student sees it.

The two turns are already in the account -- the diagnostic asked them
through the service -- so this opens that conversation in the page and
photographs it, rather than typing into a busy page.

Usage:
    python diagnostics/_shoot_the_follow_up_from_the_history.py [out-folder]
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
        context = browser.new_context(viewport={"width": 1180, "height": 1000})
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
        page.wait_for_timeout(6000)

        # The conversation with the two turns in it: the smallest element
        # that names it and holds no delete button.
        opened = page.evaluate(
            """() => {
                const all = Array.from(document.querySelectorAll('#history *'));
                const matches = all.filter(function (node) {
                    const text = (node.innerText || '').trim();
                    return text.indexOf('when is next semester') >= 0
                        && text.indexOf('2 turns') >= 0
                        && text.indexOf('\\u2715') < 0;
                });
                if (!matches.length) return 'no match';
                matches.sort(function (a, b) {
                    return a.querySelectorAll('*').length - b.querySelectorAll('*').length;
                });
                const node = matches[0];
                node.click();
                return (node.innerText || '').slice(0, 80);
            }"""
        )
        print("opened:", opened)
        page.wait_for_timeout(8000)

        path = folder / "the-follow-up.png"
        element = page.query_selector("#thread")
        if element is not None:
            element.screenshot(path=str(path))
        else:
            page.screenshot(path=str(path))
        print("wrote", path)

        print("--- the thread ---")
        print(page.evaluate("() => (document.querySelector('#thread') || document.body).innerText")[:2500])

        context.close()
        browser.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
