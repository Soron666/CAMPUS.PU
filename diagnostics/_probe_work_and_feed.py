"""The last two shapes: the coursework list, and the calendar's own feed.

The Classwork tab has a URL of its own -- ``/w/<course>/t/all`` -- so
the reader can go straight there.  This prints what the list looks
like, and then looks for the calendar's private feed, which the
calendar's own settings page shows as a readonly field.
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

        # ---- the coursework list -------------------------------------
        print("=" * 70)
        print("the coursework list")
        page.goto(
            "https://classroom.google.com/w/ODg1NzczOTYxNzQ1/t/all",
            wait_until="domcontentloaded",
            timeout=60000,
        )
        page.wait_for_timeout(10000)
        print("  ended at:", page.url)
        body = page.inner_text("body")
        print("  the text:")
        print(body[:3000])

        print()
        print("  the shape of the list:")
        shape = page.evaluate(
            """() => {
                var out = [];
                var nodes = document.querySelectorAll(
                    'li[data-material-id], [role="listitem"], [jsname="YEVVod"], li'
                );
                for (var i = 0; i < nodes.length && i < 25; i++) {
                    var node = nodes[i];
                    var text = (node.innerText || '').replace(/\\s+/g, ' ').trim();
                    if (!text || text.length > 400) continue;
                    var attrs = {};
                    for (var j = 0; j < node.attributes.length; j++) {
                        var name = node.attributes[j].name;
                        if (name.indexOf('data-') === 0 || name === 'jsname' || name === 'role') {
                            attrs[name] = node.attributes[j].value;
                        }
                    }
                    out.push({tag: node.tagName.toLowerCase(), attrs: attrs, text: text.slice(0, 260)});
                }
                return out;
            }"""
        )
        print(json.dumps(shape, indent=1)[:4500])

        # ---- the calendar's own feed ----------------------------------
        print()
        print("=" * 70)
        print("the calendar's private feed, from its own settings page")
        page.goto(
            "https://calendar.google.com/calendar/u/0/settings",
            wait_until="domcontentloaded",
            timeout=60000,
        )
        page.wait_for_timeout(9000)
        feeds = page.evaluate(
            """() => {
                var out = [];
                var nodes = document.querySelectorAll('input, textarea, [contenteditable]');
                for (var i = 0; i < nodes.length; i++) {
                    var value = nodes[i].value || nodes[i].getAttribute('value') || '';
                    var text = nodes[i].innerText || '';
                    if (value && value.indexOf('calendar/ical') >= 0) {
                        out.push({tag: nodes[i].tagName.toLowerCase(), value: value});
                    }
                    if (text && text.indexOf('calendar/ical') >= 0) {
                        out.push({tag: nodes[i].tagName.toLowerCase(), text: text.slice(0, 300)});
                    }
                }
                return out;
            }"""
        )
        print(json.dumps(feeds, indent=1)[:2000])

        if not feeds:
            print("  the settings page did not show the feed.  The page text:")
            print(page.inner_text("body")[:1500])

        browser.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
