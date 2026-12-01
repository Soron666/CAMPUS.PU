"""Can a real browser read the student's Classroom and Calendar?

The raw request works for Classroom (200, the student's own page) but
the page is a shell that fills itself in with JavaScript, and Calendar
bounces to a sign-in wall.  A browser is what the student used to sign
in with, so the question is what a browser holding the same cookies
sees.

This loads both pages in Chrome with the stored session cookies, waits
for the page to settle, and reports what rendered.
"""

from __future__ import annotations

import pathlib
import sys
import tempfile

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
sys.path.insert(0, str(INSTALL))
TMP = pathlib.Path(tempfile.gettempdir())


def main() -> int:
    from campus_pu.accounts import AccountStore
    from campus_pu.config import Settings
    from campus_pu.personal import PersonalResolver
    from playwright.sync_api import sync_playwright

    # The accounts live in one place on the machine now, and the running
    # service reads that place -- so the session is started **there**, or
    # the service is asked as a stranger.
    settings = Settings.from_env()
    store = AccountStore(
        pathlib.Path(settings.accounts_db),
        master_key=pathlib.Path(settings.accounts_key),
    )
    session = None
    for user in store.list_users():
        if not store.connector_for(user, "google"):
            continue
        resolver = PersonalResolver(account_store=store, user=user, settings=settings)
        session = resolver._google_session()
        print("account:", user.email, "cookies:", len(session.cookies))
    store.close()
    if session is None:
        raise SystemExit("no google session")

    with sync_playwright() as driver:
        browser = driver.chromium.launch(channel="chrome", headless=False)
        context = browser.new_context(viewport={"width": 1400, "height": 950})
        context.add_cookies(
            [
                {
                    "name": cookie["name"],
                    "value": cookie["value"],
                    "domain": cookie["domain"],
                    "path": cookie.get("path", "/"),
                    "secure": bool(cookie.get("secure", False)),
                    "httpOnly": bool(cookie.get("http_only", False)),
                    **(
                        {"expires": float(cookie["expires"])}
                        if float(cookie.get("expires", -1) or -1) > 0
                        else {}
                    ),
                }
                for cookie in session.cookies
            ]
        )
        page = context.new_page()

        for label, url, shot in (
            ("CLASSROOM", "https://classroom.google.com/", "campus-pu-browser-classroom.png"),
            ("CALENDAR", "https://calendar.google.com/calendar/u/0/r", "campus-pu-browser-calendar.png"),
        ):
            print()
            print("=" * 70)
            print(label, url)
            page.goto(url, wait_until="domcontentloaded", timeout=60000)
            page.wait_for_timeout(9000)
            print("  ended at:", page.url)
            title = page.title()
            print("  title:", title[:120])
            text = page.inner_text("body")[:1500]
            print("  --- the text of the page ---")
            print(text)
            page.screenshot(path=str(TMP / shot), full_page=False)
            print("  screenshot:", TMP / shot)

        browser.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
