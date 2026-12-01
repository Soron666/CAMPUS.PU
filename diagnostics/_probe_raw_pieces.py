"""The raw pieces of a course card and of a coursework item.

The reader works, but it guesses at three things: which part of a card
is the teacher, what a piece of coursework is called, and what the
student has done with it.  This prints the raw pieces so the rules can
be written against what Google actually says.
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
        cards = page.evaluate(
            """() => {
                var out = [];
                var list = document.querySelectorAll('li[data-course-id]');
                for (var i = 0; i < list.length; i++) {
                    var card = list[i];
                    var parts = [];
                    var nodes = card.querySelectorAll('*');
                    for (var j = 0; j < nodes.length; j++) {
                        var text = (nodes[j].innerText || '').replace(/\\s+/g, ' ').trim();
                        if (!text || text.length > 80) continue;
                        parts.push(text);
                    }
                    out.push({id: card.getAttribute('data-course-id'), parts: parts});
                }
                return out;
            }"""
        )
        print("=" * 70)
        print("the parts of every course card")
        for card in cards:
            print()
            print("  course", card.get("id"))
            for part in card.get("parts") or []:
                print("     ", repr(part))

        print()
        print("=" * 70)
        print("the coursework items of one course")
        page.goto(
            "https://classroom.google.com/w/ODg1NzczOTYxNzQ1/t/all",
            wait_until="domcontentloaded",
            timeout=60000,
        )
        page.wait_for_timeout(9000)
        items = page.evaluate(
            """() => {
                var out = [];
                var nodes = document.querySelectorAll('li[data-stream-item-id]');
                for (var i = 0; i < nodes.length; i++) {
                    var node = nodes[i];
                    var pieces = [];
                    var inner = node.querySelectorAll('*');
                    for (var j = 0; j < inner.length; j++) {
                        var text = (inner[j].innerText || '').replace(/\\s+/g, ' ').trim();
                        if (!text || text.length > 120) continue;
                        pieces.push({
                            tag: inner[j].tagName.toLowerCase(),
                            jsname: inner[j].getAttribute('jsname') || '',
                            aria: inner[j].getAttribute('aria-label') || '',
                            text: text
                        });
                    }
                    out.push({
                        kind: node.getAttribute('data-stream-item-type'),
                        text: (node.innerText || '').replace(/\\s+/g, ' ').trim(),
                        pieces: pieces
                    });
                }
                return out;
            }"""
        )
        for item in items:
            print()
            print("  kind", item.get("kind"))
            print("  text:", repr(item.get("text")))
            for piece in item.get("pieces") or []:
                print(
                    "     %-8s jsname=%-10s aria=%-40s %s"
                    % (
                        piece.get("tag"),
                        piece.get("jsname"),
                        (piece.get("aria") or "")[:40],
                        repr(piece.get("text")),
                    )
                )

        browser.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
