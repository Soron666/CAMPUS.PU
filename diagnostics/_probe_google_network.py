"""Is there a structured answer behind the page?

Google's web apps draw themselves with JavaScript, and the JavaScript
gets its data from a batchexecute call whose answer is JSON.  If that
answer can be read, the reader can stop scraping hashed class names
and read a structure instead.

This listens to the network while Classroom and the Calendar load, and
prints what comes back.
"""

from __future__ import annotations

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

        seen: list[tuple[str, str, int, str]] = []

        def watch(response) -> None:
            url = response.url
            if "batchexecute" not in url and "/data/" not in url and "list" not in url:
                return
            try:
                body = response.text()
            except Exception:  # noqa: BLE001
                return
            seen.append((response.request.method, url.split("?")[0][:120], len(body), body))

        page.on("response", watch)

        for label, url in (
            ("CLASSROOM", "https://classroom.google.com/"),
            ("CALENDAR", "https://calendar.google.com/calendar/u/0/r"),
        ):
            print()
            print("=" * 70)
            print(label)
            seen.clear()
            page.goto(url, wait_until="domcontentloaded", timeout=60000)
            page.wait_for_timeout(10000)
            print("  calls that may carry data:", len(seen))
            for method, short, size, body in seen[:8]:
                print("  ---", method, short, size, "bytes")
                print("      ", body[:300].replace("\n", " "))

        browser.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
