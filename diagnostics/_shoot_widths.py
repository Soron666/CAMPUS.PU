"""The chat at three widths: wide, narrow, and very narrow.

The band the cat stood on is gone, and she stands in the margin beside
the conversation -- or, when the window is too narrow for a margin, in a
corner made for her.  The three widths show all three cases.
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
        token = store.start_session(user)
        break
    store.close()

    with sync_playwright() as driver:
        browser = driver.chromium.launch(channel="chrome", headless=True)
        for width, height, name in ((1280, 860, "wide"), (1000, 760, "narrow"), (820, 700, "tight")):
            context = browser.new_context(viewport={"width": width, "height": height})
            context.add_cookies([{
                "name": "campus_pu_session", "value": token,
                "domain": "127.0.0.1", "path": "/",
            }])
            page = context.new_page()
            page.goto(BASE + "/", wait_until="domcontentloaded")
            page.wait_for_timeout(1800)
            page.evaluate("() => document.documentElement.setAttribute('data-theme', 'dark')")
            page.wait_for_timeout(500)
            tight = page.evaluate("() => document.getElementById('app').classList.contains('tight')")
            floor = page.evaluate(
                """() => {
                    var f = document.getElementById('pupaFloor');
                    var c = document.querySelector('.composer-wrap');
                    return {
                        floor: f ? Math.round(f.getBoundingClientRect().height) : -1,
                        composer: c ? Math.round(c.getBoundingClientRect().top) : -1,
                    };
                }"""
            )
            print(f"{name} ({width}px): tight={tight} floor={floor['floor']}px")
            page.screenshot(path=str(TMP / f"campus-pu-width-{name}.png"))
            context.close()
        browser.close()
    print("the pictures are in", TMP)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
