"""A conversation in the dark theme, with the student signed in."""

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
        token = store.start_session(user)
        break
    store.close()

    with sync_playwright() as driver:
        browser = driver.chromium.launch(channel="chrome", headless=True)
        context = browser.new_context(viewport={"width": 1280, "height": 860})
        context.add_cookies([{
            "name": "campus_pu_session", "value": token,
            "domain": "127.0.0.1", "path": "/",
        }])
        page = context.new_page()
        page.goto(BASE + "/", wait_until="domcontentloaded")
        page.wait_for_timeout(2000)
        page.evaluate("() => document.documentElement.setAttribute('data-theme', 'dark')")
        # Open the first chat in the list.
        chats = page.query_selector_all(".chat-item, .history-item, .chat-row")
        print("chat rows:", len(chats))
        if chats:
            chats[0].click()
            page.wait_for_timeout(2500)
        page.screenshot(path=str(TMP / "campus-pu-dark-chat.png"))
        print("the chat:", TMP / "campus-pu-dark-chat.png")
        browser.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
