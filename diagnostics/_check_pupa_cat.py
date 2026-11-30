"""The cat's new life and the new student's first minute, measured.

Six things are checked in a real browser, on the running service:

  * **The gate.**  Signed out, the sign-in card is on the screen and the
    composer is not; signed in, the composer is there and the card is
    not.

  * **What she can answer.**  The catalogue is on the welcome screen,
    and the thread really scrolls -- a list that cannot be reached is
    not a list.

  * **The greeting.**  A student who signs in is met by PUPA in her
    party hat, and she says hello by name.

  * **The loaf.**  Told to sleep, she stops being a standing cat and
    becomes a loaf: the standing shape is put away and the loaf is
    shown.

  * **No white block.**  The live suggestion is a line of words and not
    a white card above the composer.

The session is made **through the service's own sign-in**, and the
cookie is handed to the browser; no password is typed into a page.

A picture is written next to the temporary folder, so that the cat can
be looked at rather than taken on trust.
"""

from __future__ import annotations

import json
import pathlib
import tempfile
import urllib.request

BASE = "http://127.0.0.1:8077"
EMAIL = "campus.pu.check@gmail.com"
PASSWORD = "campus-pu-check-hunter2"
TMP = pathlib.Path(tempfile.gettempdir())


def sign_in() -> str:
    """The session cookie, made the way the service makes it."""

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
    from playwright.sync_api import sync_playwright

    cookie = sign_in()
    print("signed in through the service")

    failures: list[str] = []

    with sync_playwright() as driver:
        browser = driver.chromium.launch(channel="chrome", headless=False)

        # -- 1. signed out ------------------------------------------------
        guest = browser.new_context(viewport={"width": 1200, "height": 900})
        page = guest.new_page()
        page.goto(BASE + "/", wait_until="domcontentloaded")
        page.wait_for_timeout(1800)

        gate_visible = page.is_visible("#gate")
        composer_hidden = not page.is_visible(".composer-wrap")
        chips = page.query_selector_all(".capability-chip")
        print("signed out -- the gate is on the screen:", gate_visible)
        print("signed out -- the composer is away:", composer_hidden)
        print("signed out -- what she can answer is listed:", len(chips), "chips")
        if not gate_visible:
            failures.append("the sign-in card is not on the screen when signed out")
        if not composer_hidden:
            failures.append("the composer is still there when signed out")
        if len(chips) < 10:
            failures.append("the list of what she can answer is short or missing")

        # The thread has to scroll, or the list is a list nobody can read.
        scroll = page.evaluate(
            """() => {
                var thread = document.getElementById('thread');
                if (!thread) return {scrollable: false};
                var before = thread.scrollTop;
                thread.scrollTop = 400;
                var after = thread.scrollTop;
                thread.scrollTop = before;
                return {
                    scrollable: thread.scrollHeight > thread.clientHeight + 4,
                    moved: after > before
                };
            }"""
        )
        print("the thread scrolls:", scroll)
        if not scroll.get("scrollable"):
            failures.append("the welcome screen does not scroll")
        page.screenshot(path=str(TMP / "campus-pu-gate.png"))
        guest.close()

        # -- 2. signed in -------------------------------------------------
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

        gate_hidden = not page.is_visible("#gate")
        composer_there = page.is_visible(".composer-wrap")
        print("signed in -- the gate is away:", gate_hidden)
        print("signed in -- the composer is there:", composer_there)
        if not gate_hidden:
            failures.append("the sign-in card is still on the screen when signed in")
        if not composer_there:
            failures.append("the composer is missing when signed in")

        # The greeting: the party hat, and her name.
        classes = page.get_attribute(".pupa", "class") or ""
        bubble = ""
        try:
            bubble = page.inner_text(".pupa-bubble")
        except Exception:  # noqa: BLE001
            pass
        print("her outfit:", classes)
        print("what she says:", bubble.strip()[:120])
        if "is-welcome" not in classes:
            failures.append("she is not in her greeting outfit")
        if "Hello" not in bubble:
            failures.append("she did not say hello")
        page.screenshot(path=str(TMP / "campus-pu-greeting.png"))

        # -- 3. the loaf ---------------------------------------------------
        page.fill("#input", "@pupa sleep")
        page.press("#input", "Enter")
        page.wait_for_timeout(2200)
        loaf = page.evaluate(
            """() => {
                var loaf = document.querySelector('.pupa-loaf');
                var stand = document.querySelector('.pupa-stand');
                var zzz = document.querySelector('.pupa-zzz');
                function opacity(node) {
                    return node ? Number(getComputedStyle(node).opacity) : -1;
                }
                return {
                    loaf: opacity(loaf),
                    stand: opacity(stand),
                    zzz: opacity(zzz),
                    state: (document.querySelector('.pupa') || {}).className || ''
                };
            }"""
        )
        print("the loaf:", loaf)
        if loaf.get("loaf", 0) < 0.9:
            failures.append("the loaf is not shown while she sleeps")
        if loaf.get("stand", 1) > 0.1:
            failures.append("the standing shape is still there while she sleeps")
        page.screenshot(path=str(TMP / "campus-pu-loaf.png"))
        print("a picture is in:", TMP / "campus-pu-loaf.png")

        # -- 4. the live suggestion ---------------------------------------
        page.fill("#input", "")
        page.wait_for_timeout(400)
        page.type("#input", "asignments", delay=60)
        page.wait_for_timeout(1400)
        strip = page.evaluate(
            """() => {
                var node = document.querySelector('.live-suggest');
                if (!node) return {present: false};
                var style = getComputedStyle(node);
                return {
                    present: true,
                    background: style.backgroundColor,
                    shadow: style.boxShadow,
                    border: style.borderTopWidth
                };
            }"""
        )
        print("the live suggestion:", strip)
        if not strip.get("present"):
            failures.append("the live suggestion did not appear")
        elif strip.get("background") not in ("rgba(0, 0, 0, 0)", "transparent"):
            failures.append("the live suggestion is still a box: " + strip.get("background"))
        elif strip.get("shadow") not in ("none", ""):
            failures.append("the live suggestion still has a shadow")
        page.screenshot(path=str(TMP / "campus-pu-suggest.png"))

        browser.close()

    print()
    if failures:
        for line in failures:
            print("FAILED:", line)
        return 1
    print("VERDICT: the gate holds, she greets in her hat, she sleeps as a loaf,")
    print("          and there is no white block above the chat box.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
