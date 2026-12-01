"""The calendar's events, in the calendar's own words.

The week view draws the events itself, and the private feed no longer
answers for the primary calendar.  So this reads the whole page text,
looks for the elements that carry an event, and tries the month view as
well -- the month view lists the events of each day, which is easier to
take apart than a grid.
"""

from __future__ import annotations

import pathlib
import re
import sys

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
sys.path.insert(0, str(INSTALL))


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

        page.goto("https://calendar.google.com/calendar/u/0/r", wait_until="domcontentloaded", timeout=60000)
        page.wait_for_timeout(12000)
        text = page.inner_text("body")
        print("=" * 70)
        print("the whole calendar text,", len(text), "characters")
        print(text[:6000])

        print()
        print("=" * 70)
        print("the elements that look like events")
        found = page.evaluate(
            """() => {
                var out = [];
                var nodes = document.querySelectorAll('*');
                for (var i = 0; i < nodes.length; i++) {
                    var node = nodes[i];
                    var label = node.getAttribute('aria-label') || '';
                    var title = node.getAttribute('title') || '';
                    var id = node.getAttribute('data-eventid') || node.getAttribute('data-event-id') || '';
                    if (!label && !title && !id) continue;
                    var own = (node.innerText || '').replace(/\\s+/g, ' ').trim();
                    if (own.length > 90) continue;
                    out.push({
                        tag: node.tagName.toLowerCase(),
                        jsname: node.getAttribute('jsname') || '',
                        id: id,
                        aria: label,
                        title: title,
                        text: own
                    });
                    if (out.length > 60) break;
                }
                return out;
            }"""
        )
        for item in found:
            print(" ", item)

        print()
        print("=" * 70)
        print("the month view")
        try:
            page.get_by_text("Month", exact=True).first.click(timeout=8000)
        except Exception as error:  # noqa: BLE001
            print("  could not switch to the month view:", error)
        page.wait_for_timeout(6000)
        print(page.inner_text("body")[:4000])

        browser.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
