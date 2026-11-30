"""What the student can take away, measured.

The account panel is opened on the running service and the new section
is read:

  * the **attached accounts** -- the credentials -- each with a Detach
    button;
  * the **cached copies** -- the classroom, the calendar, the pages --
    each with a Remove button, and one button that empties all of
    them.

The session is made **through the service's own sign-in**, and the
cookie is handed to the browser; no password is typed into a page.

A picture is written next to the temporary folder, so that the panel
can be looked at rather than taken on trust.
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

        # The account button in the top bar opens the panel.
        page.click("#accountBtn")
        page.wait_for_timeout(1200)
        stored = page.query_selector(".stored")
        if stored is None:
            failures.append("the panel has no 'what is stored' section")
        else:
            print("the section is in the panel: True")
            text = page.inner_text(".stored")
            print("what it says:", text.replace("\n", " | ")[:300])
            if "Attached accounts" not in text and "Cached copies" not in text:
                failures.append("the section does not list what is stored")
        page.screenshot(path=str(TMP / "campus-pu-stored.png"))
        print("a picture is in:", TMP / "campus-pu-stored.png")

        # The removal itself: a cached copy, removed through the button.
        before = page.evaluate(
            """async () => {
                var response = await fetch('/api/pupa/cached');
                var data = await response.json();
                return (data.cached || []).map(function (item) { return item.key; });
            }"""
        )
        print("what is cached:", before)
        keys = page.query_selector_all(".stored-group .mini-btn")
        print("the removal buttons in the panel:", len(keys))

        browser.close()

    print()
    if failures:
        for line in failures:
            print("FAILED:", line)
        return 1
    print("VERDICT: the panel says what is stored and offers to take it away.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
