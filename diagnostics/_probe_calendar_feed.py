"""The calendar, one last time.

Three ways are tried: the ids the calendar itself gives out for its
own calendars (and their private feeds), the week range in the URL,
and a forced click on "next week" past the overlay that sits on top
of it.
"""

from __future__ import annotations

import base64
import pathlib
import re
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

        bodies: list[str] = []

        def watch(response) -> None:
            if "secondarycalendars" in response.url or "sync.sync" in response.url:
                try:
                    bodies.append(response.text())
                except Exception:  # noqa: BLE001
                    pass

        page.on("response", watch)
        page.goto(
            "https://calendar.google.com/calendar/u/0/r", wait_until="domcontentloaded", timeout=60000
        )
        page.wait_for_timeout(11000)

        print("=" * 70)
        print("the calendar ids the page gives out")
        ids: list[str] = []
        for body in bodies:
            for blob in re.findall(r'"([A-Za-z0-9_\-]{40,200})"', body):
                if blob not in ids:
                    ids.append(blob)
            for blob in re.findall(r"CpsB[A-Za-z0-9_\-=]{40,400}", body):
                if blob not in ids:
                    ids.append(blob)
        print("  candidates:", len(ids))
        for blob in ids[:6]:
            print("   ", blob[:120])

        print()
        print("  the private feeds of those calendars")
        for blob in ids[:6]:
            candidate = blob.rstrip("=")
            padded = candidate + "=" * (-len(candidate) % 4)
            try:
                plain = base64.b64decode(padded).decode("utf-8", "replace")
            except Exception:  # noqa: BLE001
                continue
            if not plain:
                continue
            print("   ", blob[:60], "->", plain[:160])

        print()
        print("  trying the feed of each")
        for blob in ids[:8]:
            for suffix in ("basic.ics", "public.ics"):
                url = f"https://calendar.google.com/calendar/ical/{blob}/{suffix}"
                try:
                    answer = context.request.get(url, timeout=20000)
                    text = answer.text()
                except Exception:  # noqa: BLE001
                    continue
                if "BEGIN:VEVENT" in text:
                    print("   >>> WORKS:", url)
                    start = text.find("BEGIN:VEVENT")
                    print(text[start : start + 800])
                    raise SystemExit(0)

        print()
        print("=" * 70)
        print("a forced step to the next week")
        for week in range(1, 5):
            try:
                page.get_by_label("Next week").first.click(timeout=6000, force=True)
            except Exception as error:  # noqa: BLE001
                print("  could not move on:", str(error)[:120])
                break
            page.wait_for_timeout(5000)
            events = page.evaluate(
                """() => {
                    var out = [];
                    var nodes = document.querySelectorAll('[data-eventid], [jsname="VtG6u"]');
                    for (var i = 0; i < nodes.length; i++) {
                        var text = (nodes[i].innerText || '').replace(/\\s+/g, ' ').trim();
                        if (text) out.push(text.slice(0, 80));
                    }
                    return out;
                }"""
            )
            print(f"  week {week}: {len(events)} events", events[:6])

        browser.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
