"""Signing in to Google in a real browser.

Google refuses a sign-in it does not trust.  Asked as a script, it
answers with a captcha -- and a captcha cannot be solved by a program,
so no amount of cleverness in the HTTP client will get past it.  That
was proved against the real service: the direct route answered with the
robot wall, every time.

The answer to that is not to give up on the password.  It is to **stop
pretending to be a program**.  A real browser window opens on the
student's own screen; Google's own form asks for the address and the
password; and the student is there to answer a captcha or a two-factor
code if Google asks for one.  That is the sign-in a human would have
done, and Google has no reason to refuse it.

What comes back is the **same session** the direct route produces -- a
cookie list -- so the rest of the assistant cannot tell which door the
student came through, and the password is never kept either way.

Four things are deliberate here:

* **The browser is the student's own Chrome, and it is started here.**
  A browser started *by the automation library* carries a switch that
  says it is being automated.  Every page can read that switch, and
  Google answers such a browser with "This browser or app may not be
  secure" -- which is exactly what happened: the window opened, the
  form was filled in correctly, and Google refused it for being
  automated rather than for anything the student did.  So Chrome is
  started here, with nothing on the command line that says "program",
  and the automation library is *attached* to it afterwards over the
  DevTools protocol.  The measurement is in
  `diagnostics/_check_google_browser.py`: the browser this module
  starts answers `navigator.webdriver` with `false`, and the one the
  automation library starts answers `true`.
* **A refusal is named by reading the page.**  Google says why on the
  page it shows, so the words on the page are what decides whether this
  was a wrong password, a second factor, a captcha or a refusal of the
  browser.  "Google did not accept that" is not an answer the student
  can act on.
* **The profile is temporary.**  A fresh profile is made for the
  sign-in and deleted afterwards, so the session that comes back is the
  encrypted one the account store keeps and not a second copy lying
  about on the disk.
* **Nothing is claimed that did not happen.**  If the window closes
  without a session, that is what is reported, with the reason.

When Google refuses the *browser* and not the password, the sign-in is
tried once more with the student's own hands: a fresh window opens,
nothing is typed into it, and the student types the address and the
password themselves.  A password typed by a person into a plain Chrome
window is the one thing Google cannot call automation.

The module is optional in the sense that the assistant runs without it:
if Playwright is not installed, :func:`available` says so and the panel
says how to get it.
"""

from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path
from typing import Any, Callable

from .google_session import GoogleAuthError, GoogleSession

#: Where the sign-in starts.
SIGN_IN_URL = "https://accounts.google.com/signin"

#: The cookies that only a signed-in Google session carries.  The same
#: list the direct route looks for, so a session from either door is
#: recognised the same way.
AUTH_COOKIES = ("SID", "SSID", "HSID", "APISID", "SAPISID", "__Secure-3PSID")

#: The domains the session's cookies come from.  A cookie that belongs
#: to another site is not Google's and is not kept.
_GOOGLE_DOMAINS = ("google.com", "accounts.google.com", "googleapis.com")

#: How long the window waits for the student.  A captcha is a human
#: being asked to look at something, and three minutes is short enough
#: that an abandoned attempt does not keep a browser open all evening.
DEFAULT_TIMEOUT = 180

#: How long Google is given to answer about the address.  Google says
#: "Loading" while it decides, and it decides slowly when it has been
#: asked a few times in a row: a second attempt on the same address
#: was still loading after forty seconds.  The wait is for Google's
#: own answer, and it is bounded, so a form that never answers is a
#: failure the student hears about rather than a hang.
ADDRESS_SECONDS = 60

#: Where Chrome is on a Windows machine, when it is installed.
_CHROME_PATHS = (
    Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
    Path(r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"),
    Path.home() / "AppData/Local/Google/Chrome/Application/chrome.exe",
    Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
    Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
)

#: The words Google puts on the page when it refuses, and what each
#: refusal is.  The order matters, because the general words appear on
#: the specific pages too: the browser page is named by the words no
#: other refusal uses, and the wrong-password page is named before the
#: heading both of them carry.
_REFUSALS = (
    ("may not be secure", "blocked"),
    ("try using a different browser", "blocked"),
    ("wrong password", "wrong_password"),
    ("password was incorrect", "wrong_password"),
    ("password is incorrect", "wrong_password"),
    ("incorrect password", "wrong_password"),
    ("couldn't find this account", "wrong_account"),
    ("couldn't find your google account", "wrong_account"),
    ("2-step verification", "two_factor"),
    ("two-step verification", "two_factor"),
    ("verification code", "two_factor"),
    ("confirm it's you", "two_factor"),
    ("unusual traffic", "captcha"),
    ("i'm not a robot", "captcha"),
)

#: The addresses of the pages Google uses for a captcha and for a
#: second factor.  The words of a captcha are inside a frame of their
#: own and are not in the page's text, so the address of the page is
#: the honest place to read them from.
_CAPTCHA_URL = "/sorry/"
_CHALLENGE_URL = "/challenge/"


def chrome_path() -> Path | None:
    """The student's own browser, if there is one.

    The browser that is already installed is better than one that has
    to be downloaded: it is the browser the student uses, and it needs
    no extra gigabytes.
    """

    for candidate in _CHROME_PATHS:
        if candidate.exists():
            return candidate
    return None


def available() -> bool:
    """Can this machine open a real browser?

    Playwright has to be importable and there has to be a browser to
    drive: the student's own Chrome, or the one Playwright brought.
    """

    try:
        from playwright.sync_api import sync_playwright  # noqa: F401
    except Exception:  # noqa: BLE001 - a missing package is a "no", not a crash
        return False
    if chrome_path() is not None:
        return True
    try:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as driver:
            return driver.chromium.executable_path is not None
    except Exception:  # noqa: BLE001 - no browser is a "no", not a crash
        return False


def missing_reason() -> str:
    """What the student has to install, in one sentence."""

    try:
        import playwright  # noqa: F401
    except Exception:  # noqa: BLE001
        return (
            "Signing in through a browser needs one more package: playwright. "
            "Install it with 'pip install playwright' and restart the assistant."
        )
    return (
        "Signing in through a browser needs a browser on this machine. Install "
        "Google Chrome, or run 'playwright install chromium'."
    )


def _as_cookie(cookie: dict[str, Any]) -> dict[str, Any]:
    """A browser's cookie in the shape the session keeps them in."""

    return {
        "name": str(cookie.get("name", "")),
        "value": str(cookie.get("value", "")),
        "domain": str(cookie.get("domain", "")),
        "path": str(cookie.get("path", "/")),
        "expires": float(cookie.get("expires", -1) or -1),
        "secure": bool(cookie.get("secure", False)),
        "http_only": bool(cookie.get("httpOnly", False)),
    }


def _is_google(cookie: dict[str, Any]) -> bool:
    """Is this cookie one of Google's own?"""

    domain = str(cookie.get("domain", "") or "").lstrip(".")
    return any(domain == name or domain.endswith("." + name) for name in _GOOGLE_DOMAINS)


def _session_cookies(cookies: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The cookies that make up a signed-in session."""

    kept = [_as_cookie(cookie) for cookie in cookies if _is_google(cookie)]
    names = {cookie["name"] for cookie in kept}
    if not any(name in names for name in AUTH_COOKIES):
        return []
    return kept


def _refusal(text: str, url: str = "") -> str | None:
    """Which refusal Google put on the page, if it put one.

    The words are Google's own, and they are the only honest source for
    what happened: the same form serves "wrong password", "verify it is
    you" and "this browser may not be secure", and a program that cannot
    tell them apart will tell the student that their password is wrong
    when it was their browser.

    The apostrophe is straightened before the words are looked for.
    Google writes "Couldn't" with a typographic apostrophe and the
    straight one is what the markers carry, and a refusal that is not
    recognised is a refusal that is reported as "something went wrong".
    """

    lowered = str(text or "").lower().replace(chr(8217), "'")
    for marker, reason in _REFUSALS:
        if marker in lowered:
            return reason
    address = str(url or "").lower()
    if _CAPTCHA_URL in address:
        return "captcha"
    if _CHALLENGE_URL in address:
        return "two_factor"
    return None


def _body_text(page: Any) -> str:
    """What the page says.

    A page that cannot be read says nothing, and nothing is not a
    refusal: the wait simply goes on.
    """

    try:
        return str(page.inner_text("body") or "")
    except Exception:  # noqa: BLE001 - a page that will not talk is not a verdict
        return ""


def _free_port() -> int:
    """A port nothing is listening on.

    The port is asked of the operating system rather than picked and
    hoped for: two sign-ins at once would otherwise fight over it.
    """

    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _debugger_url(port: int, deadline: float) -> str | None:
    """Where the browser says it can be reached.

    Chrome answers on this address once it is listening, and the answer
    carries the websocket address the automation library attaches to.
    The request is made without a proxy, because a proxy in the
    environment would send a question about this machine somewhere else.
    """

    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    url = "http://127.0.0.1:%d/json/version" % port
    while time.time() < deadline:
        try:
            with opener.open(url, timeout=2) as response:
                data = json.loads(response.read().decode("utf-8", "replace"))
        except Exception:  # noqa: BLE001 - not listening yet
            time.sleep(0.3)
            continue
        endpoint = data.get("webSocketDebuggerUrl")
        if endpoint:
            return str(endpoint)
        time.sleep(0.3)
    return None


def _stop(process: subprocess.Popen | None) -> None:
    """Close the browser, and everything it started.

    Chrome keeps child processes, and a child that is still running
    keeps the temporary profile locked, so the whole tree is ended and
    not just the process that was started.
    """

    if process is None:
        return
    try:
        if os.name == "nt":
            subprocess.run(
                ["taskkill", "/PID", str(process.pid), "/T", "/F"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
            )
        else:
            process.terminate()
    except Exception:  # noqa: BLE001 - the browser will go when it is closed
        pass
    try:
        process.wait(timeout=5)
    except Exception:  # noqa: BLE001
        pass


def _open_own_chrome(driver: Any, profile: Path) -> tuple[Any, subprocess.Popen] | None:
    """The student's own Chrome, started here and attached to.

    This is the part that changed after the refusal.  Chrome is started
    with a fresh profile and **no automation switch at all**, and the
    automation library is then attached to it over the DevTools
    protocol.  The browser the library starts carries a switch that
    every page can read, and Google refuses a browser that says it is
    automated; this one does not say it.

    Returns the browser and the process, or nothing when Chrome cannot
    be started on this machine.
    """

    executable = chrome_path()
    if executable is None:
        return None
    port = _free_port()
    command = [
        str(executable),
        "--remote-debugging-port=%d" % port,
        "--user-data-dir=%s" % profile,
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-blink-features=AutomationControlled",
        "--window-size=1280,940",
        "about:blank",
    ]
    try:
        process = subprocess.Popen(
            command,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except Exception:  # noqa: BLE001 - no browser is a "no", not a crash
        return None
    endpoint = _debugger_url(port, time.time() + 25)
    if endpoint is None:
        _stop(process)
        return None
    try:
        browser = driver.chromium.connect_over_cdp(endpoint)
    except Exception:  # noqa: BLE001
        _stop(process)
        return None
    return browser, process


def _open_bundled(driver: Any) -> Any:
    """The browser the automation library brought, if there is one.

    The switch that says "this is automated" is left off and the one
    that hides it is put on.  It is the second choice -- the student's
    own Chrome is the first, because it is the browser Google knows.
    """

    try:
        return driver.chromium.launch(
            headless=False,
            ignore_default_args=["--enable-automation"],
            args=[
                "--disable-blink-features=AutomationControlled",
                "--start-maximized",
            ],
        )
    except Exception:  # noqa: BLE001 - no browser is a "no", not a crash
        return None


def _page_of(browser: Any) -> Any:
    """A page to work on.

    The browser is the student's own, so its own tab is used rather
    than a new one: a student who finds a window open on their screen
    should find their sign-in in it.
    """

    contexts = list(getattr(browser, "contexts", []) or [])
    if not contexts:
        return None
    context = contexts[0]
    pages = list(getattr(context, "pages", []) or [])
    if pages:
        return pages[0]
    try:
        return context.new_page()
    except Exception:  # noqa: BLE001
        return None


def _fill(page: Any, selectors: tuple[str, ...], text: str, timeout: int = 25) -> bool:
    """Type into the first of the selectors that is there.

    The **page's own** fill is used rather than a handle, and that is
    not a style choice: Google's page replaces the whole form between
    the address and the password, so a handle taken before the change
    is attached to nothing by the time it is used.  The page's fill
    looks the element up again, every time, and waits for it.
    """

    deadline = time.time() + max(2, timeout)
    while time.time() < deadline:
        for selector in selectors:
            try:
                page.fill(selector, text, timeout=2500)
                return True
            except Exception:  # noqa: BLE001 - the next selector may be the one
                continue
        time.sleep(0.4)
    return False


def _press_enter(page: Any) -> None:
    """Press Enter in whatever has the focus."""

    try:
        page.keyboard.press("Enter")
    except Exception:  # noqa: BLE001
        pass


def _button_enabled(page: Any, button: str) -> bool:
    """Is the form's own next button still able to be pressed?

    Google greys the button out while it is working, and a greyed
    button means the first press was taken and the form is on its way.
    So the button is what says whether the form has moved on, and a
    second press on a form that is already working is a question asked
    twice -- which Google answers slowly, if at all.
    """

    for selector in (button + " button", button):
        try:
            if page.query_selector(selector) is None:
                continue
            state = page.eval_on_selector(
                selector,
                "el => el.disabled === true"
                " || el.getAttribute('aria-disabled') === 'true'",
            )
            return not bool(state)
        except Exception:  # noqa: BLE001 - a button that will not say is a "no"
            continue
    return False


def _wait_ready(page: Any, button: str, seconds: int = 25) -> bool:
    """Wait for Google's form to be ready to be answered.

    Google's sign-in form is built by a script that takes a moment to
    arrive, and **the form does not answer the Enter key until it is
    there**: pressed too early, the address goes nowhere at all and
    the page sits on "Loading" for ever with nothing sent to Google.
    The traffic log showed it -- no request for the address was ever
    made, because the form was not there to be asked.

    The widget's own next button is the signal to wait for.  Google
    greys it out until the form is ready, so a button that can be
    pressed is a form that will answer.
    """

    deadline = time.time() + max(2, seconds)
    while time.time() < deadline:
        if _button_enabled(page, button):
            return True
        time.sleep(0.4)
    return False


def _submit(page: Any, asking: str, button: str) -> None:
    """Ask the form to go on.

    Enter is pressed first, because that is what a person does, and the
    button is clicked afterwards **only if the page is still asking,
    and its own button is still able to be pressed**: a form that
    listens for a click should not be left waiting, and a form that is
    already working -- a greyed-out button is how it says so -- should
    not be asked the same question twice.
    """

    _press_enter(page)
    time.sleep(1.5)
    if not _visible(page, asking):
        return
    if not _button_enabled(page, button):
        return
    for selector in (button + " button", button):
        try:
            if page.query_selector(selector) is not None:
                page.click(selector, timeout=2000)
                return
        except Exception:  # noqa: BLE001
            continue


def _accept_consent(page: Any) -> None:
    """Say yes to the cookie notice, if there is one.

    A browser with a fresh profile is asked about cookies the first
    time it opens a Google page, and the notice can sit on top of the
    form.  It is a click on Google's own button, and it is skipped
    quietly when there is nothing to click.
    """

    for selector in ("#LgAghd", "button:has-text('Accept all')", "#accept"):
        try:
            if page.query_selector(selector) is None:
                continue
            page.click(selector, timeout=1500)
            time.sleep(0.6)
            return
        except Exception:  # noqa: BLE001 - the notice is not the point
            continue


def _visible(page: Any, selector: str) -> bool:
    """Is this thing on the page, where the student can see it?

    Google's form carries fields that are in the document from the
    start and hidden behind the step that is showing, so "is it in the
    document" is not the question -- "can the student see it" is.  A
    test that asks the first question says the form is asking for the
    password when it is still asking for the address.
    """

    try:
        found = page.query_selector(selector)
        if found is None:
            return False
        return bool(found.is_visible())
    except Exception:  # noqa: BLE001 - a page that will not say is a "no"
        return False


def _password_is_there(page: Any) -> Callable[[], bool]:
    """Is Google's form asking for the password now?

    The form asks for the address first and the password second, and
    the second question is only asked once the first has been answered.

    **Visible** is the word that matters.  Google's page carries a
    password field that is in the document from the start, hidden
    behind the address form, and a test that only asks whether the
    field exists says "yes" while the form is still asking for the
    address.  That is not a small mistake: the sign-in then types a
    password into a field that is not there, waits for a page that
    never comes, and reports nothing for two minutes.
    """

    def there() -> bool:
        return _visible(page, 'input[type="password"]')

    return there


def _watch(
    page: Any,
    address: str,
    deadline: float,
    step: Callable[[str], None],
    ignore_refusals: bool = False,
) -> tuple[GoogleSession | None, str | None]:
    """Wait for the session, and notice a refusal while waiting.

    The window stays open and the student finishes whatever Google asks
    for -- a captcha, a second factor -- while this waits.  The wait is
    bounded, so an abandoned attempt does not keep a browser open for
    ever.

    ``ignore_refusals`` is for the wait that follows a question Google
    asked: a captcha is still on the page while the student answers it,
    and a wait that reported the captcha again would give up before the
    answer arrived.

    Returns the session, or the reason Google gave instead of one.
    """

    told = False
    while time.time() < deadline:
        try:
            cookies = page.context.cookies()
        except Exception:  # noqa: BLE001
            cookies = []
        kept = _session_cookies(cookies)
        if kept:
            return GoogleSession(email=address, cookies=kept, signed_in=True), None
        if not ignore_refusals:
            try:
                where = str(page.url or "")
            except Exception:  # noqa: BLE001
                where = ""
            reason = _refusal(_body_text(page), where)
            if reason:
                return None, reason
        if not told:
            step("waiting for Google to let the student in")
            told = True
        time.sleep(1.0)
    return None, None


#: The fields Google's form uses for the password.
_PASSWORD_FIELDS = ("#password input", 'input[name="passwd"]', 'input[type="password"]')


def _attempt(
    page: Any,
    address: str,
    secret: str,
    deadline: float,
    step: Callable[[str], None],
) -> tuple[GoogleSession | None, str | None]:
    """Fill Google's own form and see what it answers.

    The address goes in first and the password second, because that is
    the order Google's form asks for them in on a fresh profile.

    The whole of the wait is **one loop**, because Google's sign-in is a
    conversation and not a form with fields: it asks for the address,
    waits, asks for the password, waits, and may ask for a captcha or a
    code in between.  So the loop watches for the password field and
    types the password into it the moment it appears, watches for the
    session the whole time, and reads a refusal off the page the moment
    one is put there.

    And when Google is slow -- its answer about an address sometimes
    takes minutes, and sometimes never comes -- the window is **handed
    to the student** rather than the attempt being given up.  The loop
    goes on waiting, and the panel says that the window is waiting for
    them, because a person who is already looking at the form can press
    the button that a script cannot press twice.
    """

    step("asking Google for the address")
    page.goto(SIGN_IN_URL, wait_until="domcontentloaded")
    _accept_consent(page)
    # The form is built by a script, and it answers nothing until it
    # is there.  So the wait for it is the first thing that happens.
    _wait_ready(page, "#identifierNext")
    # And the cookie notice, which a fresh profile is shown, may have
    # arrived after the form did and can sit on top of it.
    _accept_consent(page)

    _fill(page, ("#identifierId", "#email", 'input[type="email"]'), address)
    _submit(page, 'input[type="email"]', "#identifierNext")

    typed = False
    asked_something = False
    nudged = False
    typing_said = False
    started = time.time()

    while time.time() < deadline:
        try:
            cookies = page.context.cookies()
        except Exception:  # noqa: BLE001
            cookies = []
        kept = _session_cookies(cookies)
        if kept:
            return GoogleSession(email=address, cookies=kept, signed_in=True), None

        try:
            where = str(page.url or "")
        except Exception:  # noqa: BLE001
            where = ""
        reason = _refusal(_body_text(page), where)
        if reason in ("captcha", "two_factor"):
            # A question, not a refusal: the student answers it in the
            # window, and the loop goes on waiting for the answer.
            if not asked_something:
                step("Google is asking for something -- answer it in the window")
                asked_something = True
        elif reason is not None:
            return None, reason

        if not typed and _password_is_there(page)():
            if not typing_said:
                step("typing the password")
                typing_said = True
            _wait_ready(page, "#passwordNext", seconds=15)
            if _fill(page, _PASSWORD_FIELDS, secret, timeout=8):
                _submit(page, 'input[type="password"]', "#passwordNext")
                typed = True
                continue

        if not nudged and time.time() - started > ADDRESS_SECONDS:
            step(
                "Google is being slow -- if the window is waiting for you, "
                "please press Next in it"
            )
            nudged = True

        time.sleep(1.0)

    return None, None


def _manually(
    page: Any, address: str, deadline: float, step: Callable[[str], None]
) -> tuple[GoogleSession | None, str | None]:
    """Wait for the student to sign in with their own hands.

    Nothing is typed into this window -- not the address and not the
    password.  Google refused the *browser*, not the password, and a
    password typed by a person into a plain Chrome window is the one
    thing Google cannot call automation.

    The sign-in page is opened all the same, because a student who is
    asked to type a password is not also asked to find the address of
    the page to type it into.
    """

    step(
        "Google refused the automated window -- a new window is open. "
        "Please type your Google address and password in it yourself"
    )
    try:
        page.goto(SIGN_IN_URL, wait_until="domcontentloaded")
    except Exception:  # noqa: BLE001 - the student can type the address in
        pass
    return _watch(page, address, deadline, step)


def sign_in(
    email: str,
    password: str,
    *,
    timeout: int = DEFAULT_TIMEOUT,
    on_step: Callable[[str], None] | None = None,
    screenshot: str | Path | None = None,
) -> GoogleSession:
    """Sign in to Google with an address and a password, in a browser.

    The window is the student's own: Google's form asks for the
    address, the password goes into it, and if Google asks for a captcha
    or a second factor the student answers it there.

    Raises :class:`GoogleAuthError` with a ``reason`` of
    ``wrong_password``, ``wrong_account``, ``two_factor``, ``blocked``,
    ``unavailable`` or ``unknown`` when the sign-in did not happen.
    """

    address = str(email or "").strip()
    secret = str(password or "")
    if not address or not secret:
        raise GoogleAuthError(
            "a Google address and a password are both needed", reason="unknown"
        )

    try:
        from playwright.sync_api import sync_playwright
    except Exception as error:  # noqa: BLE001
        raise GoogleAuthError(missing_reason(), reason="unavailable") from error

    def step(text: str) -> None:
        if on_step is not None:
            try:
                on_step(text)
            except Exception:  # noqa: BLE001 - the tell is not the point
                pass

    profile = Path(tempfile.mkdtemp(prefix="campus-pu-google-"))
    deadline = time.time() + max(30, int(timeout))

    try:
        with sync_playwright() as driver:
            step("opening a browser")
            opened = _open_own_chrome(driver, profile)
            process = None
            browser = None
            if opened is not None:
                browser, process = opened
            else:
                browser = _open_bundled(driver)
            if browser is None:
                raise GoogleAuthError(missing_reason(), reason="unavailable")

            try:
                page = _page_of(browser)
                if page is None:
                    raise GoogleAuthError(
                        "The browser opened but had no page to sign in on.",
                        reason="unavailable",
                    )
                page.set_default_timeout(30000)

                session, reason = _attempt(page, address, secret, deadline, step)

                if session is None and reason == "blocked":
                    # Google refused the browser, not the student.  Try
                    # again with the student's own hands.
                    try:
                        browser.close()
                    except Exception:  # noqa: BLE001
                        pass
                    _stop(process)
                    process = None
                    step("Google would not accept the automated window")
                    reopened = _open_own_chrome(driver, profile)
                    if reopened is None:
                        raise GoogleAuthError(
                            "Google refused this browser, and the window could "
                            "not be opened again. Please sign in to Google in "
                            "your own browser and connect again.",
                            reason="blocked",
                        )
                    browser, process = reopened
                    page = _page_of(browser)
                    if page is None:
                        raise GoogleAuthError(
                            "The browser opened but had no page to sign in on.",
                            reason="unavailable",
                        )
                    page.set_default_timeout(30000)
                    session, reason = _manually(page, address, deadline, step)

                if session is not None:
                    return session

                if screenshot:
                    _shot(page, screenshot)

                raise GoogleAuthError(
                    _message_for(reason),
                    reason=reason or "unknown",
                )
            finally:
                try:
                    browser.close()
                except Exception:  # noqa: BLE001
                    pass
                _stop(process)
    except GoogleAuthError:
        raise
    except Exception as error:  # noqa: BLE001
        raise GoogleAuthError(
            f"The browser sign-in could not be started: {error}", reason="unavailable"
        ) from error
    finally:
        # The temporary profile goes with it: the session that matters
        # is the encrypted one the account store keeps.
        shutil.rmtree(profile, ignore_errors=True)


def _shot(page: Any, screenshot: str | Path) -> None:
    """A picture of what Google said.

    Without it, "the sign-in did not finish" is all there is to go on.
    """

    try:
        page.screenshot(path=str(screenshot), full_page=False)
    except Exception:  # noqa: BLE001 - a picture is a nicety
        pass


def _message_for(reason: str | None) -> str:
    """What to tell the student, for each thing that can go wrong."""

    if reason == "wrong_password":
        return (
            "Google did not accept that address and password. The password "
            "may be wrong, or the account may use a different sign-in."
        )
    if reason == "wrong_account":
        return "Google does not know that address. Check it and try again."
    if reason == "two_factor":
        return (
            "Google asked for a second factor (a code, a key or a phone) and "
            "the window closed before it was given. Sign in once in your own "
            "browser and connect again."
        )
    if reason == "captcha":
        return (
            "Google asked for a captcha and the window closed before it was "
            "answered. Sign in once in your own browser and connect again."
        )
    if reason == "blocked":
        return (
            "Google refused this browser. Sign in to Google once in your own "
            "browser, and the assistant will read the session from there."
        )
    if reason == "unavailable":
        return missing_reason()
    return (
        "The browser window closed without a signed-in session, so nothing "
        "was connected."
    )


__all__ = [
    "AUTH_COOKIES",
    "DEFAULT_TIMEOUT",
    "available",
    "chrome_path",
    "missing_reason",
    "sign_in",
]
