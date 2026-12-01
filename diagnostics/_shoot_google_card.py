"""A picture of the Google card, on the live install.

The student is asked to press one button when Google wants the
password again, so the button has to be there, and it has to say what
it does.  This signs in as the account that has Google connected --
through the account store, so no password is typed anywhere -- opens the
account panel and writes the card out as a picture.

No secret is printed: the cookies are counted, not shown.
"""

from __future__ import annotations

import pathlib
import sys
import tempfile

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
sys.path.insert(0, str(INSTALL))
TMP = pathlib.Path(tempfile.gettempdir())
BASE = "http://127.0.0.1:8077"


def main() -> int:
    from campus_pu.accounts import AccountStore
    from campus_pu.config import Settings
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
    token = ""
    for user in store.list_users():
        if store.connector_for(user, "google"):
            token = store.start_session(user)
            print("signed in as:", user.email)
            break
    store.close()
    if not token:
        raise SystemExit("no account with Google")

    with sync_playwright() as driver:
        browser = driver.chromium.launch(channel="chrome", headless=False)
        context = browser.new_context(viewport={"width": 1400, "height": 1000})
        context.add_cookies(
            [
                {
                    "name": "campus_pu_session",
                    "value": token,
                    "domain": "127.0.0.1",
                    "path": "/",
                }
            ]
        )
        page = context.new_page()
        page.goto(BASE + "/", wait_until="domcontentloaded")
        page.wait_for_timeout(2500)

        page.click("#accountBtn")
        page.wait_for_timeout(2000)

        card = page.query_selector(".connector")
        cards = page.query_selector_all(".connector")
        for index in range(len(cards)):
            text = cards[index].inner_text()
            if "Google" in text:
                card = cards[index]
                break
        if card is None:
            raise SystemExit("the Google card was not on the page")
        print("the card says:")
        for line in card.inner_text().splitlines():
            if line.strip():
                print("   ", line.strip())
        buttons = card.query_selector_all("button")
        print("the buttons:", [b.inner_text().strip() for b in buttons])
        fields = card.query_selector_all("input")
        print("the boxes:", [(f.get_attribute("id"), f.get_attribute("type")) for f in fields])

        card.scroll_into_view_if_needed()
        page.wait_for_timeout(600)
        shot = TMP / "campus-pu-google-card.png"
        card.screenshot(path=str(shot))
        print("the picture:", shot)
        browser.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
