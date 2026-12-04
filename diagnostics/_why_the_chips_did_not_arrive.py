"""Why did the tailored chips not reach the row under the box?

The model writes the chips, the server sends them, and the row under
the box is supposed to show them first.  It does not.  So this asks
the page what it got, and what it did with it.

Usage:
    python diagnostics/_why_the_chips_did_not_arrive.py
"""

from __future__ import annotations

import pathlib
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
sys.path.insert(0, str(INSTALL))

BASE = "http://127.0.0.1:8077"
STUDENT = "241000001@student.presidency.edu.bd"


def main() -> int:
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
        problems: list[str] = []
        page.on("console", lambda message: problems.append(f"{message.type}: {message.text}"))
        page.on("pageerror", lambda error: problems.append(f"pageerror: {error}"))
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
        page.wait_for_timeout(12000)

        print("--- the tailored chips in the row ---")
        print(
            page.evaluate(
                """() => document.querySelectorAll('#paletteChips .tailored-chip').length"""
            )
        )
        print("--- what the server sends ---")
        chips = page.evaluate(
            """async () => {
                const answer = await fetch('/api/suggestions', {headers: {Accept: 'application/json'}});
                const data = await answer.json();
                return (data.chips || []).slice(0, 4).map(function (chip) {
                    return chip.title + ' | ' + (chip.sub || '') + ' | ' + (chip.question || '');
                }).join('\\n');
            }"""
        )
        print(chips)
        print("--- the console ---")
        for line in problems[-15:]:
            print(line)

        context.close()
        browser.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
