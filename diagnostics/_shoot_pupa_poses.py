"""The pictures for the answer.

Five shots of the new PUPA, taken on the live service with a real
browser: the carried pose, being petted, the greeting, the glass she
looks through, and the whole page with her in it.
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
            device_scale_factor=3,
        )
        context.add_cookies([{
            "name": "campus_pu_session", "value": cookie,
            "domain": "127.0.0.1", "path": "/",
        }])
        page = context.new_page()
        page.goto(BASE + "/", wait_until="domcontentloaded")
        page.wait_for_timeout(2500)

        # Put her in the middle of the empty margin, where there is
        # nothing behind her, and take her close.
        page.evaluate(
            "() => { const p = window.pupa; p.x = 300; p.y = 240; p.place(); }"
        )
        page.wait_for_timeout(500)

        def close(name: str, state: str) -> None:
            page.evaluate("(s) => { window.pupa.setState(s); }", state)
            page.wait_for_timeout(900)
            box = page.locator("#pupa").bounding_box()
            page.screenshot(
                path=str(TMP / ("campus-pu-pose-%s.png" % name)),
                clip={
                    "x": max(0, box["x"] - 60),
                    "y": max(0, box["y"] - 34),
                    "width": 200,
                    "height": 200,
                },
            )
            print("shot:", name)

        close("carried", "held")
        close("petted", "petted")
        close("searching", "searching")

        # The whole page, with her in her own margin and the greeting
        # in the air.
        page.evaluate("() => { window.pupa.setState('idle'); }")
        page.wait_for_timeout(400)
        page.locator("#pupa").click()
        page.wait_for_timeout(700)
        print("she says:", page.inner_text("#pupaBubbleText"))
        page.screenshot(path=str(TMP / "campus-pu-pose-hello.png"))

        # And the page with her carried, in her margin.
        page.evaluate(
            "() => { const p = window.pupa; p.x = 300; p.y = 470; p.place();"
            " p.setState('held'); p.say('I am being carried. Say nothing.', 8000); }"
        )
        page.wait_for_timeout(900)
        page.screenshot(path=str(TMP / "campus-pu-pose-page.png"))

        context.close()
        browser.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
