"""Pictures of PUPA: the moods, the clothes, and the carrying.

The page is opened, PUPA is put into each of the new moods and each of
the new clothes, and she is picked up with the mouse and carried about.
Each one is written out as a picture, because a mood that is only a
name in a stylesheet is not a mood.

Nothing is asked of the network: the page is local and the account is
the check one.
"""

from __future__ import annotations

import pathlib
import sys
import tempfile

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
sys.path.insert(0, str(INSTALL))
TMP = pathlib.Path(tempfile.gettempdir())
BASE = "http://127.0.0.1:8077"

MOODS = ["curious", "sleepy", "proud", "surprised", "playful", "stretch"]
CLOTHES = ["sweater", "raincoat", "nightcap"]


def _clip(page, pad: int = 90):
    """A square around the cat, so the pose can be seen."""

    box = page.locator("#pupa").bounding_box()
    left = max(0, box["x"] - pad)
    top = max(0, box["y"] - pad)
    return {
        "x": left,
        "y": top,
        "width": box["width"] + pad * 2,
        "height": box["height"] + pad * 2,
    }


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
        print("signed in as:", user.email)
        break
    store.close()

    with sync_playwright() as driver:
        browser = driver.chromium.launch(channel="chrome", headless=True)
        context = browser.new_context(viewport={"width": 1400, "height": 950})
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

        shot = TMP / "campus-pu-moods.png"
        for mood in MOODS:
            page.evaluate(
                "mood => { window.pupa.setState(mood); }", mood
            )
            page.wait_for_timeout(900)
            print("the mood:", mood, "->", page.evaluate("() => window.pupa.state"))
            page.screenshot(
                path=str(TMP / f"campus-pu-mood-{mood}.png"), clip=_clip(page)
            )
        page.evaluate("() => window.pupa.setState('idle')")
        page.wait_for_timeout(400)
        print("the moods:", shot)

        for costume in CLOTHES:
            page.evaluate(
                "outfit => { window.pupa.setCostume(outfit); }", costume
            )
            page.wait_for_timeout(700)
            page.screenshot(
                path=str(TMP / f"campus-pu-cloth-{costume}.png"), clip=_clip(page)
            )
        shot2 = TMP / "campus-pu-clothes.png"
        page.screenshot(path=str(shot2), clip=_clip(page))
        print("the clothes:", shot2)

        # Pick her up and carry her about, the way a hand does.
        page.evaluate("() => window.pupa.setState('idle')")
        page.wait_for_timeout(400)
        box = page.locator("#pupa").bounding_box()
        page.mouse.move(box["x"] + box["width"] / 2, box["y"] + 40)
        page.mouse.down()
        page.mouse.move(box["x"] + 160, box["y"] - 60, steps=12)
        page.wait_for_timeout(700)
        print("while she is carried:", page.evaluate("() => window.pupa.state"))
        shot3 = TMP / "campus-pu-carried.png"
        page.screenshot(path=str(shot3), clip=_clip(page))
        print("carried:", shot3)
        page.mouse.up()
        page.wait_for_timeout(900)
        print("after she is put down:", page.evaluate("() => window.pupa.state"))
        shot4 = TMP / "campus-pu-put-down.png"
        page.screenshot(path=str(shot4), clip=_clip(page))
        print("put down:", shot4)

        browser.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
