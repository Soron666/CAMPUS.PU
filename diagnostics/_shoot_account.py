"""The account panel: the sign-in, the sign-up, and which copy this is.

The student asked for both doors to work.  So the panel is opened, the
sign-up form is shown, and the copy of CAMPUS.PU it belongs to is read
off the page.
"""

from __future__ import annotations

import pathlib
import sys
import tempfile

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
sys.path.insert(0, str(INSTALL))
TMP = pathlib.Path(tempfile.gettempdir())
BASE = "http://127.0.0.1:8077"


def main() -> int:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as driver:
        browser = driver.chromium.launch(channel="chrome", headless=True)
        context = browser.new_context(viewport={"width": 1320, "height": 860})
        page = context.new_page()
        page.goto(BASE + "/", wait_until="domcontentloaded")
        page.wait_for_timeout(2500)

        # The gate says which copy this is.
        where = page.inner_text("[data-service-where]")
        print("the gate says:", where.strip())

        # The sign-up door.
        page.click("#gateSignUp")
        page.wait_for_timeout(1200)
        has_form = page.query_selector("#signUpEmail") is not None
        print("the sign-up form is there:", has_form)
        again = page.inner_text("[data-service-where]")
        print("the panel says:", again.strip())
        page.screenshot(path=str(TMP / "campus-pu-signup.png"))

        # And the sign-in door, with a wrong password, says something
        # the student can act on.
        page.keyboard.press("Escape")
        page.wait_for_timeout(600)
        page.click("#accountBtn")
        page.wait_for_timeout(1200)
        page.fill("#signInEmail", "241000001@student.presidency.edu.bd")
        page.fill("#signInPassword", "not-the-password")
        page.press("#signInPassword", "Enter")
        page.wait_for_timeout(2500)
        message = page.inner_text("#signInPassword + .account-message")
        print("a wrong password says:", message.strip()[:200])
        page.screenshot(path=str(TMP / "campus-pu-signin-fail.png"))
        context.close()
        browser.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
