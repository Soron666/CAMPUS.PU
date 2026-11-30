"""Can a real browser sign in to Google?

The captcha is the answer to a scripted sign-in, and a captcha cannot be
solved by a program -- so the fix is to stop pretending to be one and
open a window the student can use.

That was not enough on its own.  The first version of this route opened
a window, filled Google's form in correctly, and was refused by
Google's own "This browser or app may not be secure" page, because a
browser started by the automation library says in every page that it is
being automated.  So this check **measures** the difference between the
two browsers rather than assuming it:

* the browser this project starts itself and attaches to, and
* the browser the automation library starts,

and then it asks Google's own form about an address and reports **the
words Google answers with**.  Those words are the evidence:

* the password field appearing means the browser was accepted and the
  address was taken;
* "Couldn't find this account" means the same thing about a browser --
  the form worked;
* "This browser or app may not be secure" means the browser was
  refused, and that is the failure this route exists to avoid.

Google is also slow to answer about an address -- sometimes a minute,
sometimes longer -- so a run that gets no answer at all is reported as
**inconclusive** rather than as a pass or a failure.  A check that
cannot tell a pass from a failure is not a check.

The temporary browser profile is checked afterwards, because a profile
left on the disk would be a second copy of the session.
"""

from __future__ import annotations

import pathlib
import sys
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from campus_pu.integrations import google_browser  # noqa: E402
from campus_pu.integrations.google_session import GoogleAuthError  # noqa: E402


def _webdriver_of(driver, profile: pathlib.Path, own: bool) -> str:
    """What the page can tell about the browser it is running in.

    ``navigator.webdriver`` is the flag Google reads.  A browser that
    answers ``true`` is announcing that it is automated.
    """

    opened = google_browser._open_own_chrome(driver, profile) if own else None
    browser = None
    process = None
    if opened is not None:
        browser, process = opened
    else:
        browser = google_browser._open_bundled(driver)
    if browser is None:
        return "no browser could be opened"
    try:
        page = google_browser._page_of(browser)
        if page is None:
            return "the browser had no page"
        page.goto("https://example.com", wait_until="domcontentloaded")
        value = page.evaluate("() => navigator.webdriver")
        agent = page.evaluate("() => navigator.userAgent")
        return "navigator.webdriver=%s | %s" % (value, str(agent)[:70])
    except Exception as error:  # noqa: BLE001 - the measurement is best effort
        return "could not be measured: %s" % error
    finally:
        try:
            browser.close()
        except Exception:  # noqa: BLE001
            pass
        google_browser._stop(process)


def _what_google_answers(driver, address: str, seconds: int = 90) -> tuple[str, str]:
    """Ask Google's form about an address and report what it says.

    The whole of the form is walked: the address, then the password,
    then the verdict.  Returns the verdict and the words.  The verdict
    is one of ``password_asked`` (Google took the address and wants the
    password), a refusal name, ``no_verdict`` (Google asked for the
    password and then said nothing), or an empty string when Google did
    not answer at all.
    """

    profile = pathlib.Path(tempfile.mkdtemp(prefix="campus-pu-check-"))
    opened = google_browser._open_own_chrome(driver, profile)
    if opened is None:
        return "", "no browser could be opened"
    browser, process = opened
    body = ""
    traffic: list[str] = []
    try:
        page = google_browser._page_of(browser)
        if page is None:
            return "", "the browser had no page"
        page.set_default_timeout(20000)

        # What the browser asked for, and what it got.  A form that is
        # "Loading" for ever is a request that never came back, and
        # this is where that shows up.
        def note_request(request) -> None:
            traffic.append("-> %s" % str(request.url)[:96])

        def note_response(response) -> None:
            traffic.append("<- %s %s" % (response.status, str(response.url)[:88]))

        def note_failure(request) -> None:
            traffic.append("!! %s %s" % (request.failure, str(request.url)[:80]))

        page.on("request", note_request)
        page.on("response", note_response)
        page.on("requestfailed", note_failure)

        page.goto(google_browser.SIGN_IN_URL, wait_until="domcontentloaded")
        google_browser._accept_consent(page)
        google_browser._wait_ready(page, "#identifierNext")
        google_browser._fill(
            page,
            ("#identifierId", "#email", 'input[type="email"]'),
            address,
        )
        google_browser._submit(page, 'input[type="email"]', "#identifierNext")

        typed = False
        for _ in range(max(1, seconds // 3)):
            time.sleep(3)
            try:
                body = str(page.inner_text("body") or "")
            except Exception:  # noqa: BLE001
                body = ""
            reason = google_browser._refusal(body, page.url)
            if reason:
                print("   the traffic:")
                for line in traffic[-14:]:
                    print("     ", line)
                return reason, body
            if not typed and google_browser._password_is_there(page)():
                # The form took the address and wants the password.  Type
                # one that is wrong on purpose, so that Google's own
                # answer to a wrong password is the thing being read.
                google_browser._fill(
                    page,
                    google_browser._PASSWORD_FIELDS,
                    "not-the-real-password",
                    timeout=5,
                )
                google_browser._submit(page, 'input[type="password"]', "#passwordNext")
                typed = True
                continue
            if typed:
                print("   the traffic:")
                for line in traffic[-14:]:
                    print("     ", line)
                return "no_verdict", body
        print("   the traffic:")
        for line in traffic[-14:]:
            print("     ", line)
        return "", body
    finally:
        try:
            browser.close()
        except Exception:  # noqa: BLE001
            pass
        google_browser._stop(process)


def main() -> int:
    print("playwright available:", google_browser.available())
    print("the student's own browser:", google_browser.chrome_path())
    if not google_browser.available():
        print("FAILED: no browser to drive")
        return 1

    from playwright.sync_api import sync_playwright

    with sync_playwright() as driver:
        print("\n-- the browser this project starts and attaches to --")
        own = _webdriver_of(
            driver, pathlib.Path(tempfile.mkdtemp(prefix="campus-pu-check-")), True
        )
        print("  ", own)
        print("\n-- the browser the automation library starts --")
        bundled = _webdriver_of(
            driver, pathlib.Path(tempfile.mkdtemp(prefix="campus-pu-check-")), False
        )
        print("  ", bundled)

        stamp = str(int(time.time()))[-6:]
        address = "campus.pu.check%s@gmail.com" % stamp
        print("\n-- what Google's own form says about an address --")
        print("   the address:", address)
        verdict, body = _what_google_answers(driver, address, seconds=90)
        print("   Google's answer:", verdict or "(no answer)")
        print("   its words:", " | ".join(body.split("\n")[:10]))

    before = set(pathlib.Path(tempfile.gettempdir()).glob("campus-pu-google-*"))

    steps: list[str] = []

    def tell(step: str) -> None:
        steps.append(step)
        print("   step:", step)

    print("\n-- the sign-in as the student would meet it --")
    started = time.time()
    shot = pathlib.Path(tempfile.gettempdir()) / "campus-pu-google-check.png"
    reason = ""
    try:
        session = google_browser.sign_in(
            "campus.pu.check%s@student.presidency.edu.bd" % str(int(time.time()))[-6:],
            "not-the-real-password",
            timeout=120,
            on_step=tell,
            screenshot=str(shot),
        )
        print("a session came back:", session.signed_in)
    except GoogleAuthError as error:
        reason = error.reason
        print("no session:", error.reason, "|", str(error)[:160])
    print("   seconds:", round(time.time() - started, 1))
    print("   what Google said is in:", shot, shot.exists())

    after = set(pathlib.Path(tempfile.gettempdir()).glob("campus-pu-google-*"))
    left = after - before
    print("\nthe temporary profile was removed:", not left, sorted(str(p) for p in left))

    print("\nthe steps it went through:")
    for step in steps:
        print("  -", step)

    wanted = {"opening a browser", "asking Google for the address"}
    missing = wanted - set(steps)
    print("\nall the steps happened:", not missing, sorted(missing))

    # The verdict.  The words on Google's page are the evidence.
    print()
    if verdict == "blocked" or reason == "blocked":
        print("VERDICT: Google refused the browser, not the password.")
        return 1
    if verdict in ("password_asked", "wrong_account", "wrong_password"):
        print("VERDICT: Google accepted the browser and answered its own form.")
        return 0
    if verdict:
        print("VERDICT: Google answered with %s -- the browser was not refused." % verdict)
        return 0
    print("VERDICT: inconclusive -- Google did not answer about the address.")
    print("         The browser was not refused, but nothing was proved either.")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
