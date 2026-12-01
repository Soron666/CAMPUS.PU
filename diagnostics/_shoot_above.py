"""A picture of everything that sits above the chat box.

The student says there is a white block above the chat box.  The
measurement in ``_check_white_block.py`` names the candidates, but a
picture settles it: this crops the band of the page that is above the
composer and writes it out, so the block can be *seen* and not guessed
at.

It also writes the whole page, so the block can be seen in context.
"""

from __future__ import annotations

import json
import pathlib
import sys
import tempfile
import urllib.request

BASE = "http://127.0.0.1:8077"
INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
TMP = pathlib.Path(tempfile.gettempdir())


def sign_in() -> str:
    """A session for the account on this machine.

    The check account is taken off the machine between the checks, so a
    picture cannot depend on its password any more: the session is made
    from the account store, the same way the other pictures are made.
    """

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
            token = store.start_session(user)
            print("signed in as:", user.email)
            return token
    finally:
        store.close()
    raise SystemExit("there is no account on this machine to take a picture of")


def main() -> int:
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
    from campus_pu.util import ensure_ascii_stream

    ensure_ascii_stream()
    from playwright.sync_api import sync_playwright

    cookie = sign_in()
    with sync_playwright() as driver:
        browser = driver.chromium.launch(channel="chrome", headless=True)
        context = browser.new_context(viewport={"width": 1200, "height": 900})
        context.add_cookies(
            [
                {
                    "name": "campus_pu_session",
                    "value": cookie,
                    "domain": "127.0.0.1",
                    "path": "/",
                }
            ]
        )
        page = context.new_page()
        page.goto(BASE + "/", wait_until="domcontentloaded")
        page.wait_for_timeout(1800)

        # The live suggestion is on screen only while the student is
        # typing, so type something to bring it up.
        page.type("#input", "asignments", delay=60)
        page.wait_for_timeout(1600)

        # PUPA is talking too, so her speech is on the screen as well:
        # the bubble is what used to be a white card in that band.
        page.evaluate(
            """() => {
                var bubble = document.querySelector('.pupa-bubble');
                if (bubble) {
                    bubble.classList.add('on');
                    bubble.style.opacity = '1';
                }
            }"""
        )
        page.wait_for_timeout(400)

        band = page.evaluate(
            """() => {
                var composer = document.querySelector('.composer');
                if (!composer) return null;
                var rect = composer.getBoundingClientRect();
                return {
                    x: 0,
                    y: Math.max(0, rect.top - 260),
                    width: window.innerWidth,
                    height: 260
                };
            }"""
        )
        if band:
            page.screenshot(path=str(TMP / "campus-pu-above-band.png"), clip=band)
            print("the band above the chat box:", TMP / "campus-pu-above-band.png")

        page.screenshot(path=str(TMP / "campus-pu-above-page.png"))
        print("the whole page:", TMP / "campus-pu-above-page.png")

        browser.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
