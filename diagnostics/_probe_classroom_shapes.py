"""The shapes the reader has to read.

A browser can see the student's Classroom and Calendar; the question is
how to take the answer out of the page without guessing at class names
that Google changes whenever it feels like it.  So this looks for the
hooks Google itself puts in the markup:

  * the course cards, and what identifies a course;
  * the coursework list on a course page;
  * the calendar, through the ICS the same cookies can fetch.

Nothing is written; this only reports.
"""

from __future__ import annotations

import json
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

        print("=" * 70)
        print("headless: does Classroom still fill itself in?")
        page.goto("https://classroom.google.com/", wait_until="domcontentloaded", timeout=60000)
        page.wait_for_timeout(8000)
        print("  ended at:", page.url)
        print("  title:", page.title()[:100])

        shapes = page.evaluate(
            """() => {
                var out = {};

                // Anything that says it is a course.
                var cards = document.querySelectorAll('[data-course-id], [data-course-name]');
                out.courseCards = [];
                for (var i = 0; i < cards.length && i < 12; i++) {
                    var node = cards[i];
                    out.courseCards.push({
                        tag: node.tagName.toLowerCase(),
                        courseId: node.getAttribute('data-course-id') || '',
                        courseName: node.getAttribute('data-course-name') || '',
                        text: (node.innerText || '').replace(/\\s+/g, ' ').trim().slice(0, 120)
                    });
                }

                // Every link that points at a course.
                var links = document.querySelectorAll('a[href*="/c/"]');
                out.courseLinks = [];
                for (var j = 0; j < links.length && j < 12; j++) {
                    out.courseLinks.push({
                        href: links[j].getAttribute('href'),
                        text: (links[j].innerText || '').replace(/\\s+/g, ' ').trim().slice(0, 90)
                    });
                }

                // The heading of a course: the first strong text in a card.
                var headings = document.querySelectorAll(
                    'h1, h2, h3, [role="heading"], [jsname="sMocEe"]'
                );
                out.headings = [];
                for (var k = 0; k < headings.length && k < 20; k++) {
                    out.headings.push((headings[k].innerText || '').replace(/\\s+/g, ' ').trim().slice(0, 80));
                }
                return out;
            }"""
        )
        print(json.dumps(shapes, indent=1)[:3500])

        print()
        print("=" * 70)
        print("the calendar, through the same cookies (ICS)")
        for url in (
            "https://calendar.google.com/calendar/ical/p/basic.ics",
            "https://calendar.google.com/calendar/ical/p/public.ics",
        ):
            try:
                answer = context.request.get(url, timeout=30000)
                text = answer.text()
                print(" ", url)
                print("    status:", answer.status, " length:", len(text))
                if "BEGIN:VEVENT" in text:
                    print("    it holds events. The first one:")
                    start = text.find("BEGIN:VEVENT")
                    print(text[start : start + 700])
                    break
                else:
                    print("    the first 200 characters:", text[:200].replace("\n", " | "))
            except Exception as error:  # noqa: BLE001 - the point is to see it
                print(" ", url, "!!", type(error).__name__, error)

        browser.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
