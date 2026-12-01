"""Where the calendar's events can be seen.

The week that opens is empty, and the private feed no longer answers
for the primary calendar.  So this tries the other views of the same
calendar, and walks forward a few weeks in case the events are simply
further on.
"""

from __future__ import annotations

import pathlib
import sys

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
sys.path.insert(0, str(INSTALL))

VIEWS = (
    ("the month, by parameter", "https://calendar.google.com/calendar/u/0/r?mode=MONTH"),
    ("the month, by path", "https://calendar.google.com/calendar/u/0/r/month"),
    ("the agenda", "https://calendar.google.com/calendar/u/0/r/agenda"),
    ("the embed", "https://calendar.google.com/calendar/u/0/embed?src=primary&mode=MONTH&showTitle=0&showTabs=0&showCalendars=0"),
    ("the schedule", "https://calendar.google.com/calendar/u/0/r/schedule"),
)


def main() -> int:
    from campus_pu.accounts import AccountStore
    from campus_pu.config import Settings
    from campus_pu.personal import PersonalResolver
    from campus_pu.util import ensure_ascii_stream
    from playwright.sync_api import sync_playwright

    ensure_ascii_stream()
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
    store.close()
    if session is None:
        raise SystemExit("no google session")

    cookies = [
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

    with sync_playwright() as driver:
        browser = driver.chromium.launch(channel="chrome", headless=True)
        context = browser.new_context(viewport={"width": 1500, "height": 1000})
        context.add_cookies(cookies)
        page = context.new_page()

        for label, url in VIEWS:
            print()
            print("=" * 70)
            print(label, url)
            try:
                page.goto(url, wait_until="domcontentloaded", timeout=45000)
            except Exception as error:  # noqa: BLE001
                print("  !!", type(error).__name__, str(error)[:160])
                continue
            page.wait_for_timeout(9000)
            print("  ended at:", page.url)
            print("  title:", page.title()[:100])
            text = page.inner_text("body")
            # The part of the page that is not the chrome.
            tail = text[text.find("Previous month") :] if "Previous month" in text else text
            print("  the text after the chrome:")
            print(tail[:2500])

        print()
        print("=" * 70)
        print("walking forward a few weeks")
        page.goto(
            "https://calendar.google.com/calendar/u/0/r",
            wait_until="domcontentloaded",
            timeout=60000,
        )
        page.wait_for_timeout(9000)
        for week in range(1, 7):
            try:
                page.get_by_label("Next week").first.click(timeout=8000)
            except Exception as error:  # noqa: BLE001
                print("  could not move on:", error)
                break
            page.wait_for_timeout(5000)
            text = page.inner_text("body")
            tail = text[text.find("Switch to Tasks") :] if "Switch to Tasks" in text else text
            print()
            print(f"  --- week {week}: {len(tail)} characters of grid")
            print("  ", tail[:900].replace("\n", " | "))

        browser.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
