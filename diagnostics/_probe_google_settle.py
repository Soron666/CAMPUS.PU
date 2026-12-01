"""What does Google's own journey look like, second by second?

The reader refused the calendar because the address said
``accounts.google.com``.  But the calendar behind that address was
drawn and ready -- so the question is whether the address is a step of
Google's journey (a cookie check) or a wall (a sign-in).

This watches the address every second, counts the event chips as they
appear, and -- when the page is a password challenge -- writes out the
shape of the form, so the reader can answer it the way a person would.
"""

from __future__ import annotations

import json
import pathlib
import sys
import tempfile

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
sys.path.insert(0, str(INSTALL))
TMP = pathlib.Path(tempfile.gettempdir())

WATCH_SECONDS = 22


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
        print("account:", user.email, "cookies:", len(session.cookies))
    store.close()
    if session is None:
        raise SystemExit("no google session")

    with sync_playwright() as driver:
        browser = driver.chromium.launch(channel="chrome", headless=True)
        context = browser.new_context(viewport={"width": 1500, "height": 1000})
        context.add_cookies(
            [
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
        )
        page = context.new_page()

        for label, url in (
            ("CALENDAR", "https://calendar.google.com/calendar/u/0/r"),
            ("CLASSROOM", "https://classroom.google.com/"),
        ):
            print()
            print("=" * 74)
            print(label, url)
            page.goto(url, wait_until="domcontentloaded", timeout=60000)
            seen: list[str] = []
            for second in range(WATCH_SECONDS):
                page.wait_for_timeout(1000)
                address = str(page.url)
                chips = len(page.query_selector_all("[data-eventid]"))
                cards = len(page.query_selector_all("li[data-course-id]"))
                marker = f"{second:>2}s chips={chips} cards={cards} {address[:96]}"
                if not seen or seen[-1].split(" ", 2)[-1] != marker.split(" ", 2)[-1]:
                    seen.append(marker)
                if chips or cards:
                    break
            for line in seen:
                print("   ", line)

            print("   ended at:", page.url[:160])
            print("   title:", page.title()[:120])
            body = page.inner_text("body")[:400].replace("\n", " | ")
            print("   text:", body)

            if "challenge" in str(page.url) or "signin" in str(page.url):
                shape = page.evaluate(
                    """() => {
                        var out = {inputs: [], buttons: [], frames: []};
                        var inputs = document.querySelectorAll('input');
                        for (var i = 0; i < inputs.length; i++) {
                            var node = inputs[i];
                            out.inputs.push({
                                id: node.id || '',
                                name: node.getAttribute('name') || '',
                                type: node.getAttribute('type') || '',
                                aria: node.getAttribute('aria-label') || ''
                            });
                        }
                        var buttons = document.querySelectorAll('button');
                        for (var k = 0; k < buttons.length; k++) {
                            var button = buttons[k];
                            out.buttons.push({
                                id: button.id || '',
                                text: (button.innerText || '').replace(/\\s+/g, ' ').trim().slice(0, 40)
                            });
                        }
                        var frames = document.querySelectorAll('iframe');
                        for (var m = 0; m < frames.length; m++) {
                            out.frames.push(frames[m].id || frames[m].name || '(unnamed)');
                        }
                        return out;
                    }"""
                )
                print("   the form:", json.dumps(shape)[:1400])
                page.screenshot(path=str(TMP / "campus-pu-challenge.png"))
                print("   screenshot:", TMP / "campus-pu-challenge.png")

        browser.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
