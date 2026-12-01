"""A close look at PUPA.

The cat is 78 pixels wide, so a screenshot of the whole page cannot
show whether her paw really is over her face.  This magnifies her --
the browser's own zoom, on the page, for the picture only -- and takes
a close shot of each of the new poses.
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
            device_scale_factor=5,
        )
        context.add_cookies([{
            "name": "campus_pu_session", "value": cookie,
            "domain": "127.0.0.1", "path": "/",
        }])
        page = context.new_page()
        page.goto(BASE + "/", wait_until="domcontentloaded")
        page.wait_for_timeout(2500)

        # Put her where the picture is easy to take.
        page.evaluate(
            "() => { const p = window.pupa;"
            " p.x = 420; p.y = 260; p.place(); }"
        )
        page.wait_for_timeout(600)

        def shot(name: str, state: str) -> None:
            page.evaluate("(s) => { window.pupa.setState(s); }", state)
            page.wait_for_timeout(700)
            box = page.locator("#pupa").bounding_box()
            page.screenshot(
                path=str(TMP / ("campus-pu-zoom-%s.png" % name)),
                clip={
                    "x": max(0, box["x"] - 46),
                    "y": max(0, box["y"] - 26),
                    "width": 170,
                    "height": 186,
                },
            )
            print("shot:", name, box)

        shot("carried", "held")
        shot("petted", "petted")
        shot("searching", "searching")
        shot("idle", "idle")

        context.close()
        browser.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
