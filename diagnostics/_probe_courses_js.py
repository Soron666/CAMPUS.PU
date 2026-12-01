"""The reader's own card reader, on the live page.

The reader works, but the teacher came back empty and one piece of
coursework kept its icon in the name.  This runs the reader's own
JavaScript against the page and prints what it returned, and the parts
it had to work with, so the rules can be corrected against the truth.
"""

from __future__ import annotations

import json
import pathlib
import sys

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
sys.path.insert(0, str(INSTALL))


def main() -> int:
    from campus_pu.accounts import AccountStore
    from campus_pu.config import Settings
    from campus_pu.integrations import google_pages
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

    with sync_playwright() as driver:
        browser = driver.chromium.launch(channel="chrome", headless=True)
        context = browser.new_context(viewport={"width": 1500, "height": 1000})
        context.add_cookies(google_pages._cookies(session))
        page = context.new_page()
        page.goto("https://classroom.google.com/", wait_until="domcontentloaded", timeout=60000)
        page.wait_for_timeout(9000)

        print("what the reader's own JavaScript returns:")
        print(json.dumps(page.evaluate(google_pages._COURSES_JS), indent=1))

        print()
        print("the parts of the first card, with their index:")
        parts = page.evaluate(
            """() => {
                var card = document.querySelector('li[data-course-id]');
                if (!card) return [];
                var out = [];
                var nodes = card.querySelectorAll('*');
                for (var j = 0; j < nodes.length; j++) {
                    var text = (nodes[j].innerText || '').replace(/\\s+/g, ' ').trim();
                    if (!text || text.length > 80) continue;
                    out.push(text);
                }
                return out;
            }"""
        )
        for index, part in enumerate(parts):
            print("  %2d %r" % (index, part))

        browser.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
