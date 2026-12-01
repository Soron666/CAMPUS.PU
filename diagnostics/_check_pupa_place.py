"""Where is PUPA, and where is the chat box?

The page keeps its own note about the cat (``data-pupa``): where she is,
where the floor is, and where the composer is.  This reads that note and
says plainly whether she is below the chat box.
"""

from __future__ import annotations

import json
import pathlib
import sys
import tempfile

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
sys.path.insert(0, str(INSTALL))
TMP = pathlib.Path(tempfile.gettempdir())
BASE = "http://127.0.0.1:8077"


def note(page) -> dict:
    raw = page.get_attribute("#pupa", "data-pupa")
    try:
        return json.loads(raw or "{}")
    except ValueError:
        return {}


def show(label: str, data: dict) -> None:
    print("\n--", label)
    box = data.get("box") or []
    composer = data.get("composer") or []
    floor = data.get("floorBox") or []
    print("   PUPA's box:     %s" % (box,))
    print("   the composer:   %s" % (composer,))
    print("   the floor band: %s" % (floor,))
    print("   her y: %s | the floor line: %s"
          % (data.get("y"), (data.get("floor") or [None, None, None])[2]))
    if len(box) != 4:
        print("   -> she has no box")
        return
    feet = box[3]
    if len(composer) == 4 and composer[3] > composer[1]:
        # The composer is on the page: she must be above it.
        print("   -> she is %s the chat box"
              % ("BELOW" if feet > composer[1] else "above"))
    elif len(floor) == 4:
        # The composer is hidden: the floor band is the edge of the page.
        print("   -> she is %s the floor line"
              % ("BELOW" if feet > floor[1] else "above"))


def main() -> int:
    from playwright.sync_api import sync_playwright

    # A session of the student's own, so the composer is on the page and
    # the question "is she below the chat box" has a chat box to be
    # below.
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
    token = ""
    for user in store.list_users():
        token = store.start_session(user)
        break
    store.close()

    with sync_playwright() as driver:
        browser = driver.chromium.launch(channel="chrome", headless=True)
        for label, width, height in (
            ("a normal window", 1320, 860),
            ("a short window", 1320, 560),
        ):
            context = browser.new_context(viewport={"width": width, "height": height})
            page = context.new_page()
            page.goto(BASE + "/", wait_until="domcontentloaded")
            page.wait_for_timeout(3000)
            show(label, note(page))
            page.screenshot(path=str(TMP / ("campus-pu-gate-%s.png" % height)))
            page.evaluate(
                "() => { const t = document.getElementById('thread');"
                " if (t) t.scrollTop = t.scrollHeight; }"
            )
            page.wait_for_timeout(1200)
            show(label + ", after the conversation scrolls", note(page))
            context.close()

        # Signed in: the composer is there, and that is the chat box.
        context = browser.new_context(viewport={"width": 1320, "height": 860})
        context.add_cookies([{
            "name": "campus_pu_session", "value": token,
            "domain": "127.0.0.1", "path": "/",
        }])
        page = context.new_page()
        page.goto(BASE + "/", wait_until="domcontentloaded")
        page.wait_for_timeout(3000)
        show("signed in", note(page))
        page.screenshot(path=str(TMP / "campus-pu-signed-in.png"))
        context.close()
        browser.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
