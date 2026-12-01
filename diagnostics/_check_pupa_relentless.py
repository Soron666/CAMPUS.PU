"""Is she really struggling, and does she really keep saying so?

A still picture cannot tell whether a cat is squirming: a held pose
that is only *slightly* different from the standing pose looks the
same however much it is animated.  So this takes three shots a third of
a second apart, reads the transforms off the parts that are supposed to
be moving, and watches the bubble for seven seconds to see whether she
keeps at it.
"""

from __future__ import annotations

import pathlib
import sys
import tempfile

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
sys.path.insert(0, str(INSTALL))
TMP = pathlib.Path(tempfile.gettempdir())
BASE = "http://127.0.0.1:8077"

#: The parts that have to be moving while she is carried.
MOVING = (
    ".pupa-torso",
    ".pupa-head",
    ".pupa-carried-leg-front",
    ".pupa-carried-leg-back",
    ".pupa-carried-arm-out",
    ".pupa-carried-paw-up",
    ".pupa-tail",
    ".pupa-ears",
)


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


def transforms(page) -> dict:
    return page.evaluate(
        """(selectors) => {
            var out = {};
            selectors.forEach(function (sel) {
                var node = document.querySelector(sel);
                out[sel] = node
                    ? getComputedStyle(node).transform
                    : "(missing)";
            });
            return out;
        }""",
        list(MOVING),
    )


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
        page.evaluate(
            "() => { const p = window.pupa; p.x = 420; p.y = 260; p.place(); }"
        )
        page.wait_for_timeout(400)

        # Pick her up for real: the drag is what sets the state, and it
        # is what starts the nagging.
        box = page.locator("#pupa").bounding_box()
        page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
        page.mouse.down()
        page.mouse.move(box["x"] + box["width"] / 2 + 20, box["y"] + box["height"] / 2 - 10)
        page.wait_for_timeout(250)
        print("the state while she is held:", page.evaluate("() => window.pupa.state"))

        print("\n-- three moments, and the parts that move --")
        seen = []
        for index in range(3):
            page.wait_for_timeout(320)
            now = transforms(page)
            shot = page.locator("#pupa").bounding_box()
            page.screenshot(
                path=str(TMP / ("campus-pu-struggle-%d.png" % (index + 1))),
                clip={
                    "x": max(0, shot["x"] - 46),
                    "y": max(0, shot["y"] - 26),
                    "width": 170,
                    "height": 186,
                },
            )
            seen.append(now)
            print("   moment", index + 1)
            for sel in MOVING:
                print("      %-26s %s" % (sel, now[sel][:58]))

        moved = [
            sel for sel in MOVING if seen[0][sel] != seen[1][sel] or seen[1][sel] != seen[2][sel]
        ]
        print("\n   parts that moved between the three moments:", len(moved), "of", len(MOVING))
        for sel in MOVING:
            print("      %-26s %s" % (sel, "moving" if sel in moved else "STILL"))

        print("\n-- what she says, over seven seconds --")
        for _ in range(7):
            text = page.evaluate(
                "() => { const b = document.querySelector('#pupaBubbleText');"
                " return b ? b.textContent : ''; }"
            )
            print("   ", repr(text))
            page.wait_for_timeout(1000)

        page.mouse.up()
        page.wait_for_timeout(400)
        print("\n   the state after she is put down:", page.evaluate("() => window.pupa.state"))
        context.close()
        browser.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
