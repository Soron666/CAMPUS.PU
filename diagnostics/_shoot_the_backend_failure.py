"""What does the student see when the backend has failed?

The backend can fail -- the allowance is spent, the model has been
retired, the network is not there -- and then the answer comes back
empty.  Before this was fixed, the interface read neither ``error`` nor
``failed``, so all of that arrived as an empty bubble labelled
"answered", under a heading that said "Check the sources" -- as if the
corpus were at fault.

So a service whose backend cannot answer is started (see
``_start_live_with_a_broken_backend.ps1``), a question is asked, and
the page is photographed.  The student judges CAMPUS.PU by eye, and
this is something to judge by eye.

Two details.  The question is one the corpus answers, so the model is
really asked: a question the corpus does not cover is refused before
the model is reached, and a refusal is not a failure of the backend.
And the composer is only there for a signed-in student, so an account
is made first -- through the service's own endpoint, and never by
typing a password into the page.

The port can be given as an argument, so the same check can be pointed
at any copy.

Usage:
    "C:\\Users\\Rasel-HR\\Desktop\\CAMPUS.PU (7)\\CAMPUS.PU\\.venv\\Scripts\\python.exe" ^
        diagnostics\\_shoot_the_backend_failure.py [out-folder] [port]
"""

from __future__ import annotations

import os
import pathlib
import sys
import tempfile

sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
sys.path.insert(0, str(INSTALL))

PORT = sys.argv[2] if len(sys.argv) > 2 else os.environ.get("CAMPUS_PU_CHECK_PORT", "8079")
BASE = "http://127.0.0.1:%s" % PORT

QUESTION = "what is the credit distribution of the BSc in CSE programme?"

# An account of the throwaway service's own, not anybody's.
STUDENT = "the-broken-backend-check@student.presidency.edu.bd"
PASSWORD = "check-only-not-a-real-password"


def sign_in(context) -> None:
    """Make the account, or sign in to it, and leave the cookie behind."""

    made = context.request.post(
        BASE + "/signup",
        data={"name": "The Check", "email": STUDENT, "password": PASSWORD},
    )
    if made.ok:
        print("the account was made:", made.status)
        return
    # The account is already there -- the check has been run before --
    # so the student of this throwaway service signs in instead.
    signed = context.request.post(
        BASE + "/login",
        data={"email": STUDENT, "password": PASSWORD},
    )
    print("the account was made:", made.status, "-- signed in:", signed.status)
    if not signed.ok:
        raise SystemExit("the throwaway account could not be made or signed in")


def main() -> int:
    folder = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else pathlib.Path(tempfile.gettempdir())
    folder.mkdir(parents=True, exist_ok=True)

    from playwright.sync_api import sync_playwright

    problems: list = []

    with sync_playwright() as driver:
        browser = driver.chromium.launch(channel="chrome", headless=True)
        context = browser.new_context(viewport={"width": 1180, "height": 1000})
        page = context.new_page()
        page.set_default_timeout(60000)

        sign_in(context)

        page.goto(BASE + "/", wait_until="domcontentloaded")
        page.wait_for_timeout(3000)

        page.type("#input", QUESTION, delay=20)
        page.keyboard.press("Enter")
        # The answer comes back quickly when the key is refused, but the
        # page is given time either way: a slow answer and no answer
        # look the same from here.
        page.wait_for_timeout(25000)

        page.screenshot(path=str(folder / "the-backend-failed.png"))
        page.screenshot(path=str(folder / "the-backend-failed-full.png"), full_page=True)

        # What the page says about it.
        said = page.evaluate(
            """() => {
                var bubbles = document.querySelectorAll('.msg-bot');
                var last = bubbles[bubbles.length - 1];
                return {
                    count: bubbles.length,
                    text: last ? last.innerText : "",
                    notices: Array.from(document.querySelectorAll('.notice-label'))
                        .map(function (n) { return n.textContent; })
                };
            }"""
        )
        print("the answers on the page:", said["count"])
        print("the headings on the page:", said["notices"])
        print("---- what the student reads ----")
        print(said["text"])

        if not said["count"]:
            problems.append("there was no answer on the page at all")
        if "The model backend failed" not in said["notices"]:
            problems.append("there was no heading that said the backend failed")
        if "Check the sources" in said["notices"]:
            problems.append("the failure was still filed under 'Check the sources'")
        if "not answered" not in said["text"]:
            problems.append("the answer was not labelled 'not answered'")
        if not said["text"].strip():
            problems.append("the page showed nothing at all")
        if said["notices"].count("The model backend failed") > 1:
            problems.append("the failure was said twice")

        browser.close()

    if problems:
        print("")
        for problem in problems:
            print("FAILED:", problem)
        return 1
    print("")
    print("the failure was said, under its own heading, and the answer was not claimed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
