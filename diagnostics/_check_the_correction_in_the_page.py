"""Does the student see the lectures gone, and the correction heard?

The student judges this by eye, so this drives the **page**: it signs
in with the account's own cookie, asks "What assignments do I have?",
then says "this are lectures not assignment" -- the words the student
actually typed -- and reads the thread back.

Two screenshots are taken: the first answer, and the thread after the
correction.
"""

from __future__ import annotations

import pathlib
import sys
import tempfile

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
sys.path.insert(0, str(INSTALL))
TMP = pathlib.Path(tempfile.gettempdir())
BASE = "http://127.0.0.1:8077"

FIRST = "What assignments do I have?"
CORRECTION = "this are lectures not assignment"

#: The things that are not work to be handed in.
LECTURES = ("Lecture Slide", "Course Outline", "Class recording")


def token() -> str:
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
            return store.start_session(user)
    finally:
        store.close()
    return ""


def thread_text(page) -> str:
    return page.evaluate(
        "() => { var t = document.querySelector('#thread');"
        " return t ? t.innerText : ''; }"
    )


def ask_and_wait(page, question: str, seconds: int = 180) -> str:
    page.fill("#input", question)
    # Enter is what the student uses, and the send button stays
    # disabled until the page hears a real key.
    page.press("#input", "Enter")
    page.wait_for_timeout(1200)
    # The answer arrives as it is written, so the thread is read when
    # it stops changing.
    last = ""
    for _ in range(seconds * 2):
        page.wait_for_timeout(500)
        text = thread_text(page)
        if text == last and len(text) > 40:
            break
        last = text
    return last


def main() -> int:
    from playwright.sync_api import sync_playwright

    cookie = token()
    if not cookie:
        print("FAILED: there is no account to sign in with")
        return 1

    failures: list[str] = []
    with sync_playwright() as driver:
        browser = driver.chromium.launch(channel="chrome", headless=True)
        context = browser.new_context(
            viewport={"width": 1320, "height": 1100},
            device_scale_factor=2,
        )
        context.add_cookies([{
            "name": "campus_pu_session", "value": cookie,
            "domain": "127.0.0.1", "path": "/",
        }])
        page = context.new_page()
        page.goto(BASE + "/", wait_until="domcontentloaded")
        page.wait_for_timeout(2500)

        first = ask_and_wait(page, FIRST)
        print("=" * 70)
        print(FIRST)
        for lecture in LECTURES:
            if lecture in first:
                failures.append(f"the first answer lists {lecture!r}")
        page.screenshot(path=str(TMP / "campus-pu-assignments.png"), full_page=False)

        second = ask_and_wait(page, CORRECTION)
        print("=" * 70)
        print(CORRECTION)
        for lecture in LECTURES:
            if lecture in second:
                failures.append(f"the correction still lists {lecture!r}")
        if "could not find that in the Presidency University" in second:
            failures.append("the correction was refused with the corpus refusal")
        page.screenshot(path=str(TMP / "campus-pu-correction.png"), full_page=False)
        browser.close()

    out = pathlib.Path(__file__).with_name("_the_thread_after_the_correction.txt")
    out.write_text(
        "=== the first answer ===\n" + first + "\n\n=== after the correction ===\n" + second,
        encoding="utf-8",
    )
    print("the thread is written to:", out)

    print()
    print("screenshots:", TMP / "campus-pu-assignments.png", "|", TMP / "campus-pu-correction.png")
    if failures:
        for line in failures:
            print("FAILED:", line)
        return 1
    print("VERDICT: the student sees no lectures, and the correction is heard.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
