"""Pictures of the cat, close up.

The cat is a drawing, and a drawing has to be looked at: the loaf, the
standing shape and the greeting outfit are each photographed on their
own, so that the shape can be judged rather than taken on trust.

The session is made **through the service's own sign-in**, and the
cookie is handed to the browser; no password is typed into a page.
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
    failures: list[str] = []

    with sync_playwright() as driver:
        browser = driver.chromium.launch(channel="chrome", headless=False)
        context = browser.new_context(
            viewport={"width": 1200, "height": 900},
            device_scale_factor=3,
        )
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

        # The greeting outfit, before the nine seconds are up.
        page.wait_for_selector(".pupa.is-welcome", timeout=8000)
        page.locator(".pupa-stage").screenshot(path=str(TMP / "campus-pu-cat-welcome.png"))
        print("the greeting outfit is in:", TMP / "campus-pu-cat-welcome.png")

        # The standing shape.
        page.wait_for_timeout(9500)
        page.locator(".pupa-stage").screenshot(path=str(TMP / "campus-pu-cat-standing.png"))
        print("the standing shape is in:", TMP / "campus-pu-cat-standing.png")

        # The loaf.
        page.fill("#input", "@pupa sleep")
        page.press("#input", "Enter")
        page.wait_for_timeout(2000)
        page.locator(".pupa-stage").screenshot(path=str(TMP / "campus-pu-cat-loaf.png"))
        print("the loaf is in:", TMP / "campus-pu-cat-loaf.png")

        # The idle: the head drifts and the eyes glance.
        page.fill("#input", "@pupa wake")
        page.press("#input", "Enter")
        page.wait_for_timeout(2500)
        page.locator(".pupa-stage").screenshot(path=str(TMP / "campus-pu-cat-idle.png"))
        print("the idle is in:", TMP / "campus-pu-cat-idle.png")

        browser.close()

    print()
    if failures:
        for line in failures:
            print("FAILED:", line)
        return 1
    print("VERDICT: four pictures of the cat.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
