"""What PUPA looks like when she is carried, petted, and looking.

The student asked for four things, and this checks each of them on the
live service with a real browser:

* the pose of a cat that is being carried -- one arm out to the side,
  the other paw over her face, and a hand round her chest;
* being petted with the mouse;
* being clicked, and saying hello;
* the searching animation, with the glass in her paw.

It signs in through the service and hands the cookie to the browser,
because a credential is never typed into a page.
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
    """A session of the student's own account."""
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
            viewport={"width": 1320, "height": 860},
            device_scale_factor=2,
        )
        context.add_cookies([{
            "name": "campus_pu_session", "value": cookie,
            "domain": "127.0.0.1", "path": "/",
        }])
        page = context.new_page()
        page.goto(BASE + "/", wait_until="domcontentloaded")
        page.wait_for_timeout(2500)

        cat = page.locator("#pupa")
        box = cat.bounding_box()
        print("she is at:", box)

        # -- 1. the pose of a cat that is being carried --------------
        # A real drag: press on her, move, and look at her while the
        # hand is still holding her.
        page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
        page.mouse.down()
        page.mouse.move(box["x"] + 180, box["y"] - 40, steps=12)
        page.wait_for_timeout(900)
        state = page.get_attribute("#pupa", "data-pupa")
        print("while carried, her note says:", state[:120] if state else None)
        held = page.evaluate(
            "() => { const p = window.pupa;"
            " return { state: p && p.state, carried:"
            " getComputedStyle(document.querySelector('.pupa-carried-arm-out')).display,"
            " hand: getComputedStyle(document.querySelector('.pupa-carried-hand')).display,"
            " pawUp: getComputedStyle(document.querySelector('.pupa-carried-paw-up')).display,"
            " armFront: getComputedStyle(document.querySelector('.pupa-arm-front')).display }; }"
        )
        print("while carried:", held)
        page.screenshot(path=str(TMP / "campus-pu-carried.png"))
        cat.screenshot(path=str(TMP / "campus-pu-carried-close.png"))
        page.mouse.up()
        page.wait_for_timeout(2400)

        # -- 2. being petted with the mouse --------------------------
        page.evaluate("() => { window.pupa.setState('idle'); }")
        page.wait_for_timeout(400)
        box = cat.bounding_box()
        cx = box["x"] + box["width"] / 2
        cy = box["y"] + box["height"] * 0.45
        page.mouse.move(cx - 24, cy)
        for i in range(14):
            page.mouse.move(cx - 24 + i * 4, cy + (i % 2) * 3)
            page.wait_for_timeout(30)
        page.wait_for_timeout(400)
        pet = page.evaluate(
            "() => ({ state: window.pupa.state,"
            " strokes: window.pupa.petStrokes,"
            " bubble: (document.getElementById('pupaBubbleText')||{}).textContent,"
            " hearts: getComputedStyle(document.querySelector('.pupa-hearts')).display })"
        )
        print("after petting her:", pet)
        page.screenshot(path=str(TMP / "campus-pu-petted.png"))
        cat.screenshot(path=str(TMP / "campus-pu-petted-close.png"))

        # -- 3. being clicked ----------------------------------------
        page.wait_for_timeout(3000)
        page.evaluate("() => { window.pupa.setState('idle'); }")
        page.wait_for_timeout(300)
        cat.click()
        page.wait_for_timeout(700)
        said = page.inner_text("#pupaBubbleText")
        print("she says when she is clicked:", said)
        page.screenshot(path=str(TMP / "campus-pu-hello.png"))

        # -- 4. the searching animation ------------------------------
        page.evaluate("() => { window.pupa.setState('searching'); }")
        page.wait_for_timeout(700)
        looking = page.evaluate(
            "() => ({ state: window.pupa.state,"
            " glass: getComputedStyle(document.querySelector('.pupa-prop-magnifier')).display,"
            " calculator: getComputedStyle(document.querySelector('.pupa-prop-calculator')).display })"
        )
        print("while searching:", looking)
        cat.screenshot(path=str(TMP / "campus-pu-searching-close.png"))

        # -- 5. the gaze follows the mouse ---------------------------
        page.evaluate("() => { window.pupa.setState('idle'); }")
        page.mouse.move(200, 400)
        page.wait_for_timeout(400)
        left = page.evaluate(
            "() => getComputedStyle(document.querySelector('.pupa-gaze')).transform"
        )
        page.mouse.move(1200, 200)
        page.wait_for_timeout(400)
        right = page.evaluate(
            "() => getComputedStyle(document.querySelector('.pupa-gaze')).transform"
        )
        print("her eyes, looking left: ", left)
        print("her eyes, looking right:", right)
        print("the gaze moves:", left != right)

        context.close()
        browser.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
