"""How does the calendar give its events up?

Two ways to try: the private feed Google gives every calendar, and the
calls the page itself makes.  This tries both and prints what comes
back, so the reader can use whichever actually works.
"""

from __future__ import annotations

import pathlib
import sys

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
sys.path.insert(0, str(INSTALL))


def main() -> int:
    from campus_pu.accounts import AccountStore
    from campus_pu.config import Settings
    from campus_pu.integrations.google_session import USER_AGENT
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
        print("the private feed, with a browser's user agent")
        for url in (
            "https://calendar.google.com/calendar/ical/p/basic.ics",
            "https://calendar.google.com/calendar/u/0/ical/p/basic.ics",
            "https://calendar.google.com/calendar/ical/primary/basic.ics",
            "https://calendar.google.com/calendar/ical/primary/public.ics",
        ):
            try:
                answer = context.request.get(
                    url,
                    headers={"User-Agent": USER_AGENT, "Accept": "text/calendar,*/*"},
                    timeout=30000,
                )
                body = answer.text()
                print(" ", answer.status, len(body), url)
                if "BEGIN:VEVENT" in body:
                    start = body.find("BEGIN:VEVENT")
                    print("    >>> it holds events:")
                    print(body[start : start + 900])
                    break
                else:
                    print("    ", body[:160].replace("\n", " "))
            except Exception as error:  # noqa: BLE001 - the point is to see it
                print("  !!", url, type(error).__name__, error)

        print()
        print("=" * 70)
        print("the calls the calendar page makes")
        calls: list[tuple[str, str, int, str]] = []

        def watch(response) -> None:
            request = response.request
            if request.resource_type not in ("xhr", "fetch"):
                return
            try:
                body = response.text()
            except Exception:  # noqa: BLE001
                return
            calls.append((request.method, response.url.split("?")[0][:130], len(body), body))

        page.on("response", watch)
        page.goto("https://calendar.google.com/calendar/u/0/r", wait_until="domcontentloaded", timeout=60000)
        page.wait_for_timeout(11000)
        print("  calls:", len(calls))
        for method, url, size, body in calls[:12]:
            print("  ---", method, url, size, "bytes")
            print("      ", body[:240].replace("\n", " "))

        print()
        print("  the readable text of the week:")
        print(page.inner_text("body")[:1800])

        browser.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
