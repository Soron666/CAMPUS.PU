"""PUPA's movement and her learning, measured.

Three things are checked in a real browser, on the running service:

  * **The stride fits the walk.**  The stride the page gave the
    browser is read out of it after a walk, and the walk's own length
    is checked against it.  A walk that is not a whole number of
    strides slides for its last half stride, and that was the thing
    that was wrong.

  * **She reaches the "learning" state.**  A word is taught through
    the service, the page is watched, and the cat must reach the
    learning state and say what she has taken in.

  * **She says what she learnt.**  The bubble over her head has to
    name the word and its meaning, because a sparkle on its own tells
    a student nothing.

The session is made **through the service's own sign-in**, and the
cookie is handed to the browser; no password is typed into a page.

A picture is written next to the temporary folder, so that the
animation can be looked at rather than taken on trust.
"""

from __future__ import annotations

import json
import pathlib
import sys
import tempfile
import time
import urllib.error
import urllib.request

BASE = "http://127.0.0.1:8077"
EMAIL = "campus.pu.check@gmail.com"
PASSWORD = "campus-pu-check-hunter2"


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

    shot = pathlib.Path(tempfile.gettempdir()) / "campus-pu-learning.png"
    failures = []

    with sync_playwright() as driver:
        browser = driver.chromium.launch(channel="chrome", headless=False)
        context = browser.new_context(viewport={"width": 1100, "height": 820})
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

        # -- the learning --------------------------------------------------
        page.fill("#input", "remember that hw means homework")
        page.press("#input", "Enter")
        try:
            page.wait_for_selector(".pupa.is-learning", timeout=20000)
            print("the cat reached the learning state")
        except Exception as error:  # noqa: BLE001
            failures.append("the cat never reached the learning state: %s" % error)
        page.wait_for_timeout(600)
        state = page.get_attribute(".pupa", "class") or ""
        bubble = ""
        try:
            bubble = page.inner_text(".pupa-bubble")
        except Exception:  # noqa: BLE001
            pass
        print("her state:", state)
        print("what she says:", bubble.strip()[:120])
        if "hw" not in bubble or "homework" not in bubble:
            failures.append("she did not say what she learnt")
        try:
            page.screenshot(path=str(shot))
            print("a picture is in:", shot)
        except Exception:  # noqa: BLE001
            pass

        # -- the walk ------------------------------------------------------
        # A walk: the chip is clicked, she walks to the answer, and the
        # stride the page gave the browser is read out of it.
        chip = page.query_selector(".palette-chip")
        if chip is None:
            failures.append("there is no chip to walk for")
        else:
            chip.click()
            page.wait_for_timeout(600)
            numbers = page.evaluate(
                """() => {
                    var cat = document.querySelector('.pupa');
                    var note = cat ? cat.getAttribute('data-pupa') : null;
                    return {
                        stride: cat ? cat.style.getPropertyValue('--stride-seconds') : '',
                        duration: cat ? cat.style.transitionDuration : '',
                        note: note
                    };
                }"""
            )
            print("the stride the page gave the browser:", numbers.get("stride"))
            print("the walk's own duration:", numbers.get("duration"))
            stride = str(numbers.get("stride") or "").replace("s", "").strip()
            duration = str(numbers.get("duration") or "").replace("s", "").strip()
            try:
                steps = round(float(duration) / float(stride))
                whole = abs(steps * float(stride) - float(duration)) < 0.01
                print("the walk is %s whole strides: %s" % (steps, whole))
                if not whole:
                    failures.append("the walk is not a whole number of strides")
            except (TypeError, ValueError):
                failures.append("the stride could not be read")

        browser.close()

    print()
    if failures:
        for line in failures:
            print("FAILED:", line)
        return 1
    print("VERDICT: the stride fits the walk, and she shows that she has learnt.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
