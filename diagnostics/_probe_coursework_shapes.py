"""The last shapes: a card's parts, a course's coursework, a calendar's events.

The course cards are found.  What is still unknown is which part of a
card is the name and which is the section, what a course page calls its
coursework, and how an event is marked on the calendar.  So this walks
all three and prints the markup hooks, so the reader can be written
against what Google actually serves rather than against a guess.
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
        context = browser.new_context(viewport={"width": 1400, "height": 950})
        context.add_cookies(cookies)
        page = context.new_page()

        # ---- the parts of a course card -------------------------------
        page.goto("https://classroom.google.com/", wait_until="domcontentloaded", timeout=60000)
        page.wait_for_timeout(8000)
        card = page.evaluate(
            """() => {
                var card = document.querySelector('li[data-course-id]');
                if (!card) return null;
                var out = {courseId: card.getAttribute('data-course-id'), parts: []};
                var nodes = card.querySelectorAll('*');
                for (var i = 0; i < nodes.length && i < 60; i++) {
                    var node = nodes[i];
                    var text = (node.innerText || '').replace(/\\s+/g, ' ').trim();
                    if (!text || text.length > 80) continue;
                    out.parts.push({
                        tag: node.tagName.toLowerCase(),
                        jsname: node.getAttribute('jsname') || '',
                        aria: node.getAttribute('aria-label') || '',
                        role: node.getAttribute('role') || '',
                        cls: (node.getAttribute('class') || '').slice(0, 40),
                        text: text
                    });
                }
                return out;
            }"""
        )
        print("=" * 70)
        print("the parts of one course card")
        print(json.dumps(card, indent=1)[:4000])

        # ---- the coursework on a course page ---------------------------
        course_id = (card or {}).get("courseId", "")
        encoded = ""
        if course_id:
            import base64

            encoded = base64.b64encode(course_id.encode()).decode().rstrip("=")
        print()
        print("=" * 70)
        print("the course page for", course_id, "->", encoded)
        page.goto(
            f"https://classroom.google.com/c/{encoded}",
            wait_until="domcontentloaded",
            timeout=60000,
        )
        page.wait_for_timeout(8000)
        print("  ended at:", page.url)
        print("  title:", page.title()[:120])
        tabs = page.evaluate(
            """() => {
                var out = [];
                var nodes = document.querySelectorAll('a, [role="tab"], [jsname]');
                for (var i = 0; i < nodes.length && i < 400; i++) {
                    var node = nodes[i];
                    var text = (node.innerText || '').replace(/\\s+/g, ' ').trim();
                    var href = node.getAttribute('href') || '';
                    if (text && text.length < 30 && (href.includes('/c/') || node.getAttribute('role') === 'tab')) {
                        out.push({text: text, href: href, jsname: node.getAttribute('jsname') || ''});
                    }
                }
                return out.slice(0, 40);
            }"""
        )
        print("  the tabs:", json.dumps(tabs, indent=1)[:2500])

        print()
        print("  the text of the course page:")
        print(page.inner_text("body")[:2000])

        # ---- the events on the calendar --------------------------------
        print()
        print("=" * 70)
        print("the calendar")
        page.goto(
            "https://calendar.google.com/calendar/u/0/r",
            wait_until="domcontentloaded",
            timeout=60000,
        )
        page.wait_for_timeout(9000)
        events = page.evaluate(
            """() => {
                var out = {candidates: [], withEventId: []};
                var nodes = document.querySelectorAll('*');
                for (var i = 0; i < nodes.length; i++) {
                    var node = nodes[i];
                    var id = node.getAttribute('data-eventid') || node.getAttribute('data-event-id');
                    if (id) {
                        out.withEventId.push({
                            id: id,
                            tag: node.tagName.toLowerCase(),
                            jsname: node.getAttribute('jsname') || '',
                            text: (node.innerText || '').replace(/\\s+/g, ' ').trim().slice(0, 80)
                        });
                        continue;
                    }
                    var aria = node.getAttribute('aria-label') || '';
                    if (aria && /am|pm/i.test(aria) && aria.length < 120) {
                        out.candidates.push({
                            tag: node.tagName.toLowerCase(),
                            jsname: node.getAttribute('jsname') || '',
                            role: node.getAttribute('role') || '',
                            aria: aria
                        });
                    }
                    if (out.candidates.length > 40) break;
                }
                return out;
            }"""
        )
        print(json.dumps(events, indent=1)[:4000])
        print()
        print("  the text of the calendar page:")
        print(page.inner_text("body")[:2500])

        browser.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
