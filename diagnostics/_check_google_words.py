"""What does Google actually write on the page?

The refusal is read out of the page, so the page has to be read
properly.  This opens Google's own sign-in form, types a made-up
address into it, waits for Google to answer, and prints the words that
come back -- exactly as they are, with their punctuation -- so that the
markers in `google_browser.py` can be written against the real thing
instead of against a guess.

It also prints **where** the words were found: in the rendered text of
the page, or only in the page's code.  Those are two different places
to read a refusal from, and only one of them is the text a person
sees.
"""

from __future__ import annotations

import pathlib
import sys
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from campus_pu.integrations import google_browser  # noqa: E402

ADDRESS = "campus.pu.check@student.presidency.edu.bd"


def main() -> int:
    from playwright.sync_api import sync_playwright

    profile = pathlib.Path(tempfile.mkdtemp(prefix="campus-pu-words-"))
    with sync_playwright() as driver:
        opened = google_browser._open_own_chrome(driver, profile)
        if opened is None:
            print("FAILED: no browser")
            return 1
        browser, process = opened
        try:
            page = google_browser._page_of(browser)
            page.set_default_timeout(20000)
            page.goto(google_browser.SIGN_IN_URL, wait_until="domcontentloaded")
            google_browser._accept_consent(page)
            google_browser._fill(
                page,
                ("#identifierId", "#email", 'input[type="email"]'),
                ADDRESS,
            )
            google_browser._press_enter(page)

            print("waiting for Google to answer...")
            body = ""
            for _ in range(12):
                time.sleep(2)
                try:
                    body = str(page.inner_text("body") or "")
                except Exception as error:  # noqa: BLE001
                    print("   the body could not be read:", error)
                    body = ""
                if "account" in body.lower() and "loading" not in body.lower()[:40]:
                    break
            print("the page says:")
            print(repr(body))
            print()
            try:
                code = str(page.content() or "")
            except Exception as error:  # noqa: BLE001
                code = ""
                print("the page's code could not be read:", error)

            for marker in (
                "couldn't find this account",
                "couldn\u2019t find this account",
                "may not be secure",
            ):
                print(
                    "  marker %-42s in the rendered text: %-5s | in the code: %s"
                    % (repr(marker), marker in body.lower(), marker in code.lower())
                )
            print()
            print("what the refusal reader says:", google_browser._refusal(body, page.url))
            shot = pathlib.Path(tempfile.gettempdir()) / "campus-pu-google-words.png"
            try:
                page.screenshot(path=str(shot), full_page=False)
                print("a picture is in:", shot)
            except Exception:  # noqa: BLE001
                pass
        finally:
            try:
                browser.close()
            except Exception:  # noqa: BLE001
                pass
            google_browser._stop(process)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
