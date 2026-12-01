"""The coursework list on the Classwork tab.

The course page opens on the Stream, where the assignments appear as
posts.  The Classwork tab is the one that says which assignment is due
when and whether the student has handed it in, and that is what an
answer about "what have I missed" is made of.  So this opens the tab
and prints the markup of the list.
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
        context = browser.new_context(viewport={"width": 1500, "height": 1000})
        context.add_cookies(cookies)
        page = context.new_page()

        page.goto(
            "https://classroom.google.com/c/ODg1NzczOTYxNzQ1",
            wait_until="domcontentloaded",
            timeout=60000,
        )
        page.wait_for_timeout(9000)

        print("the tabs on the page:")
        tabs = page.evaluate(
            """() => {
                var out = [];
                var nodes = document.querySelectorAll('[role="tab"], [jsname="Nswioe"], a, button');
                for (var i = 0; i < nodes.length; i++) {
                    var text = (nodes[i].innerText || '').replace(/\\s+/g, ' ').trim();
                    if (!text || text.length > 24) continue;
                    if (!/^(Stream|Classwork|People|Grades|Announcements)$/.test(text)) continue;
                    out.push({
                        text: text,
                        tag: nodes[i].tagName.toLowerCase(),
                        role: nodes[i].getAttribute('role') || '',
                        jsname: nodes[i].getAttribute('jsname') || '',
                        aria: nodes[i].getAttribute('aria-label') || '',
                        selected: nodes[i].getAttribute('aria-selected') || ''
                    });
                }
                return out;
            }"""
        )
        print(json.dumps(tabs, indent=1))

        print()
        print("clicking Classwork")
        try:
            page.get_by_role("tab", name="Classwork").first.click(timeout=10000)
        except Exception:
            page.get_by_text("Classwork", exact=True).first.click(timeout=10000)
        page.wait_for_timeout(9000)
        print("  ended at:", page.url)
        print()
        print("the text of the classwork tab:")
        print(page.inner_text("body")[:4000])

        print()
        print("the shape of the list:")
        shape = page.evaluate(
            """() => {
                var out = [];
                var candidates = document.querySelectorAll(
                    '[role="listitem"], li, [jsname="YEVVod"], [data-material-id], [data-course-work-id]'
                );
                for (var i = 0; i < candidates.length && i < 20; i++) {
                    var node = candidates[i];
                    var text = (node.innerText || '').replace(/\\s+/g, ' ').trim();
                    if (!text || text.length > 400) continue;
                    var attrs = {};
                    for (var j = 0; j < node.attributes.length; j++) {
                        var name = node.attributes[j].name;
                        if (name.indexOf('data-') === 0 || name === 'jsname' || name === 'role') {
                            attrs[name] = node.attributes[j].value;
                        }
                    }
                    out.push({tag: node.tagName.toLowerCase(), attrs: attrs, text: text.slice(0, 300)});
                }
                return out;
            }"""
        )
        print(json.dumps(shape, indent=1)[:5000])

        browser.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
