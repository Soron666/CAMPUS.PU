"""The band above the chat box *after* a question has been asked.

The earlier measurement looked at the welcome screen.  The student has
been talking to PUPA, so the welcome screen is gone and the thread is
there.  A white card that only exists once the conversation has started
would never show up in the welcome-screen measurement.

This sends a question, lets the thread fill, and then measures and
pictures the band above the composer again.
"""

from __future__ import annotations

import json
import pathlib
import sys
import tempfile
import urllib.request

BASE = "http://127.0.0.1:8077"
EMAIL = "campus.pu.check@gmail.com"
PASSWORD = "campus-pu-check-hunter2"
TMP = pathlib.Path(tempfile.gettempdir())


def sign_in() -> str:
    request = urllib.request.Request(
        BASE + "/login",
        data=json.dumps({"email": EMAIL, "password": PASSWORD}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        response.read()
        for header in response.headers.get_all("Set-Cookie") or []:
            if header.startswith("campus_pu_session="):
                return header.split(";")[0].split("=", 1)[1]
    raise SystemExit("the service did not give a session cookie")


def main() -> int:
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
    from campus_pu.util import ensure_ascii_stream

    ensure_ascii_stream()
    from playwright.sync_api import sync_playwright

    cookie = sign_in()
    with sync_playwright() as driver:
        browser = driver.chromium.launch(channel="chrome", headless=False)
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
        page.wait_for_timeout(1500)

        # Open an existing chat so the thread is on the screen, exactly
        # as it is for a student who has been talking to PUPA.
        page.evaluate(
            """() => {
                var links = document.querySelectorAll('.chat-item, .chat-link, [data-chat-id]');
                if (links.length) links[0].click();
            }"""
        )
        page.wait_for_timeout(1500)

        page.type("#input", "what did my groups say today", delay=40)
        page.keyboard.press("Enter")
        page.wait_for_timeout(12000)

        band = page.evaluate(
            """() => {
                var composer = document.querySelector('.composer');
                if (!composer) return null;
                var rect = composer.getBoundingClientRect();
                return {
                    x: 0,
                    y: Math.max(0, rect.top - 300),
                    width: window.innerWidth,
                    height: 300
                };
            }"""
        )
        if band:
            page.screenshot(path=str(TMP / "campus-pu-thread-band.png"), clip=band)
            print("the band, in a live thread:", TMP / "campus-pu-thread-band.png")
        page.screenshot(path=str(TMP / "campus-pu-thread-page.png"))
        print("the whole page, in a live thread:", TMP / "campus-pu-thread-page.png")
        browser.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
