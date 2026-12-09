"""The row under the box, with the questions the model wrote in it.

The row held only the commands -- the same for everybody, and always
the same.  The questions the model writes from the student's own record
go there first.

Usage:
    python diagnostics/_shoot_the_row_under_the_box.py [out-folder]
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
        context = browser.new_context(viewport={"width": 1180, "height": 900})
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
        # The chips are written by the model, and the model takes a
        # moment.
        page.wait_for_timeout(22000)

        chips = page.evaluate(
            """() => {
                const nodes = Array.from(document.querySelectorAll('#paletteChips .palette-chip'));
                return nodes.map(function (node) {
                    return (node.className.indexOf('tailored-chip') >= 0 ? '* ' : '  ') + node.innerText;
                }).join('\\n');
            }"""
        )
        print("--- the row under the box ---")
        print(chips or "(no chips)")

        path = folder / "the-row-under-the-box.png"
        element = page.query_selector("#palette")
        if element is not None:
            element.screenshot(path=str(path))
        else:
            page.screenshot(path=str(path))
        print("wrote", path)

        context.close()
        browser.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
