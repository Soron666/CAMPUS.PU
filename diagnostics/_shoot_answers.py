"""The two questions, on the page, as the student sees them.

The student is signed in through the account store and the cookie is
handed to the browser: no credential is ever typed into a page.
"""

from __future__ import annotations

import pathlib
import sys
import tempfile

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
sys.path.insert(0, str(INSTALL))
TMP = pathlib.Path(tempfile.gettempdir())
BASE = "http://127.0.0.1:8077"

QUESTIONS = ("CSE437 final exam syllabus", "classroom new")


def main() -> int:
    from campus_pu.accounts import AccountStore
    from campus_pu.config import Settings
    from campus_pu.util import ensure_ascii_stream
    from playwright.sync_api import sync_playwright

    ensure_ascii_stream()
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
        context = browser.new_context(viewport={"width": 1280, "height": 860})
        context.add_cookies([
            {
                "name": "campus_pu_session", "value": token,
                "domain": "127.0.0.1", "path": "/",
            }
        ])
        page = context.new_page()
        page.goto(BASE + "/", wait_until="domcontentloaded")
        page.wait_for_timeout(2500)
        page.evaluate("() => document.documentElement.setAttribute('data-theme', 'dark')")

        for question in QUESTIONS:
            print("asking:", question)
            box = page.query_selector("#input")
            if box is None:
                print("   no composer on the page")
                break
            before = page.eval_on_selector_all(".msg-bot", "els => els.length")
            box.click()
            box.fill(question)
            page.wait_for_timeout(400)
            box.press("Enter")
            page.wait_for_timeout(800)
            # The classroom is read live, and a browser read takes a
            # while; the answer arrives when it is ready.
            ready = False
            for _ in range(70):
                page.wait_for_timeout(2000)
                state = page.evaluate(
                    """() => {
                        const bots = document.querySelectorAll('.msg-bot');
                        if (bots.length < 1) return {n: bots.length, text: ''};
                        const last = bots[bots.length - 1];
                        const answer = last.querySelector('.answer');
                        const tag = last.querySelector('.bot-tag');
                        return {
                            n: bots.length,
                            text: answer ? (answer.innerText || '') : '',
                            tag: tag ? (tag.innerText || '') : ''
                        };
                    }"""
                )
                if state["n"] > before and len(state["text"]) > 40:
                    ready = True
                    break
            if not ready:
                print("   the answer did not arrive in time")
            page.wait_for_timeout(3500)
            name = "campus-pu-" + question.split()[0].lower() + ".png"
            page.screenshot(path=str(TMP / name), full_page=True)
            print("   the picture:", TMP / name)
        browser.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
