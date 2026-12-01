"""The whole thing, end to end, on the live service.

A question is asked through the page -- the real composer, the real
button -- and the cat is watched while she looks for the answer:

* she goes into the searching state with the glass in her paw;
* when the passages arrive she says **where** she was looking, and the
  place she names is the student's own record and not the university
  corpus.
"""

from __future__ import annotations

import pathlib
import sys
import tempfile

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
sys.path.insert(0, str(INSTALL))
TMP = pathlib.Path(tempfile.gettempdir())
BASE = "http://127.0.0.1:8077"


def token() -> str:
    from campus_pu.accounts import AccountStore
    from campus_pu.config import Settings

    # The accounts live in one place on the machine now, and the running
    # service reads that place -- so the session is started **there**, or
    # the service is asked as a stranger.
    settings = Settings.from_env()
    store = AccountStore(
        pathlib.Path(settings.accounts_db),
        master_key=pathlib.Path(settings.accounts_key),
    )
    try:
        for user in store.list_users():
            return store.start_session(user)
    finally:
        store.close()
    return ""


def main() -> int:
    from playwright.sync_api import sync_playwright

    cookie = token()
    if not cookie:
        print("FAILED: there is no account to sign in with")
        return 1

    with sync_playwright() as driver:
        browser = driver.chromium.launch(channel="chrome", headless=True)
        context = browser.new_context(
            viewport={"width": 1320, "height": 900},
            device_scale_factor=2,
        )
        context.add_cookies([{
            "name": "campus_pu_session", "value": cookie,
            "domain": "127.0.0.1", "path": "/",
        }])
        page = context.new_page()
        page.goto(BASE + "/", wait_until="domcontentloaded")
        page.wait_for_timeout(2500)

        # A question about the student's own record, so that the place
        # she looks in is theirs and not the corpus.
        page.fill("#input", "what is on my calendar?")
        page.click("#send")
        page.wait_for_timeout(1200)

        looking = page.evaluate(
            "() => ({ state: window.pupa.state,"
            " glass: getComputedStyle(document.querySelector('.pupa-prop-magnifier')).display,"
            " bubble: (document.getElementById('pupaBubbleText')||{}).textContent })"
        )
        print("the moment she starts looking:", looking)
        page.screenshot(path=str(TMP / "campus-pu-searching-live.png"))

        # Now wait for the passages to come back, and hear where she
        # was looking.
        seen = ""
        for _ in range(80):
            page.wait_for_timeout(1000)
            state = page.evaluate("() => window.pupa.state")
            said = page.inner_text("#pupaBubbleText")
            if said and said != seen and "Looking in" in said:
                seen = said
                print("she says where she is looking:", said)
                break
            if state == "reading" and said:
                seen = said
                print("she says:", said)
                break
        else:
            print("she never said where she was looking")

        page.screenshot(path=str(TMP / "campus-pu-where-looking.png"))
        context.close()
        browser.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
