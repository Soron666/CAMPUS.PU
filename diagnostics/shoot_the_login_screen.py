"""Look at the login screen and the account drawer, and keep the pictures.

The student judges PUPA and the panel **by eye**, and an eye cannot be
pointed at a string in a file.  So this drives the real page in a real
browser against a service that is already running, and writes two
pictures:

* ``login.png``  -- the screen a student sees before signing in, at the
  width of a laptop window: PUPA has come in and said hello, the boxes
  are down, and **there is no sidebar and nothing else**;
* ``drawer.png`` -- the account panel with **a row for every connected
  Google account** and the form that adds another one.

It does not start a service and it does not open a browser on the
student's screen.  It talks to a service that is already running, on a
port that is given to it, because there are twenty copies of CAMPUS.PU
on this machine and they are all on different ports.

Usage::

    python diagnostics/shot_the_login_screen.py --port 8077 \\
        --email drawer-check@pu.edu.bd --password ... --out diagnostics/shots

The password is read from the environment (``CAMPUS_PU_SHOT_PASSWORD``)
as well, so it need not be written into a command that is kept.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _api(
    base: str,
    path: str,
    payload: dict | None = None,
    cookie: str = "",
    method: str = "",
):
    """One call to the service, and the answer as a dictionary.

    The method has to be said out loud when there is a body: urllib
    sends a POST unless it is told otherwise, and the connector is
    reached by a PUT.
    """

    body = None if payload is None else json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(base + path, data=body, method=method or None)
    request.add_header("Accept", "application/json")
    if body is not None:
        request.add_header("Content-Type", "application/json")
    if cookie:
        request.add_header("Cookie", cookie)
    try:
        with urllib.request.urlopen(request, timeout=30) as answer:
            return json.loads(answer.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as error:
        return {"status": error.code, "detail": error.read().decode("utf-8", "replace")}


def _sign_in(base: str, email: str, password: str) -> str:
    """Sign in through the service and bring back the session cookie."""

    request = urllib.request.Request(
        base + "/login",
        data=json.dumps({"email": email, "password": password}).encode("utf-8"),
    )
    request.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(request, timeout=30) as answer:
        raw = answer.headers.get("Set-Cookie", "")
    cookie = raw.split(";")[0].strip()
    if not cookie:
        raise SystemExit("the service did not give a session cookie")
    return cookie


def _connect_google(base: str, cookie: str, address: str) -> None:
    """Connect an address so the drawer has more than one row in it.

    The OAuth road needs a client id and a secret and nothing else, so
    it is the one road of the two that can be walked without the net.
    """

    _api(
        base,
        "/me/connectors/google",
        {
            "account": address,
            "extra": {"client_id": "shot-" + address, "client_secret": "shot"},
        },
        cookie,
        method="PUT",
    )


def _a_chromium() -> str:
    """A browser that is already on this machine.

    Playwright asks for a build of its own and does not always have it,
    and there is usually a build here already.  So the newest one under
    the Playwright folder is used when there is one, and Playwright's
    own is used when there is not.
    """

    home = Path(os.environ.get("LOCALAPPDATA", "")) / "ms-playwright"
    if not home.is_dir():
        return ""
    builds = sorted(home.glob("chromium-*/chrome-win64/chrome.exe"))
    return str(builds[-1]) if builds else ""


def _the_account() -> str:
    """The address of the account on this machine.

    The other live checks read it from ``data/student_account.txt``,
    which git ignores because it belongs to the machine and not to the
    project.  So this does the same, and falls back to the environment.
    """

    stated = ROOT / "data" / "student_account.txt"
    if stated.is_file():
        for line in stated.read_text(encoding="utf-8").splitlines():
            if line.strip():
                return line.strip()
    return os.environ.get("CAMPUS_PU_ACCOUNT", "")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, required=True, help="the port the service is on")
    parser.add_argument(
        "--email",
        default="",
        help="the account to sign in with; the one on this machine by default",
    )
    parser.add_argument("--password", default="", help="its password")
    parser.add_argument(
        "--google",
        default="",
        help="a comma-separated list of Google addresses to connect first",
    )
    parser.add_argument(
        "--chrome",
        default="",
        help="the browser to use; one that is on this machine is found by itself",
    )
    parser.add_argument(
        "--out",
        default=str(ROOT / "diagnostics" / "shots"),
        help="where the pictures are written",
    )
    arguments = parser.parse_args()

    password = arguments.password or os.environ.get("CAMPUS_PU_SHOT_PASSWORD", "")
    email = arguments.email or _the_account()
    base = "http://127.0.0.1:%d" % arguments.port
    out = Path(arguments.out)
    out.mkdir(parents=True, exist_ok=True)

    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("playwright is not in this python -- pip install playwright")
        return 1

    cookie = ""
    if email and password:
        cookie = _sign_in(base, email, password)
        for address in [one.strip() for one in arguments.google.split(",") if one.strip()]:
            _connect_google(base, cookie, address)

    with sync_playwright() as play:
        chrome = arguments.chrome or _a_chromium()
        browser = play.chromium.launch(executable_path=chrome or None)
        page = browser.new_page(viewport={"width": 1280, "height": 800})

        # The first picture is the screen **before** signing in: no
        # cookie, so the student is a stranger to the page.
        page.goto(base + "/", wait_until="networkidle")
        # The opening: she walks in, says hello, and the boxes are on
        # their way down.
        page.wait_for_timeout(1600)
        page.screenshot(path=str(out / "the-opening.png"))
        # And then the opening is over: she has taken her hat off and
        # gone back to the floor that is hers.
        page.wait_for_timeout(6400)
        page.screenshot(path=str(out / "the-login-panel.png"))

        if cookie:
            page.context.add_cookies(
                [
                    {
                        "name": "campus_pu_session",
                        "value": cookie.split("=", 1)[-1],
                        "domain": "127.0.0.1",
                        "path": "/",
                    }
                ]
            )
            page.goto(base + "/", wait_until="networkidle")
            page.wait_for_timeout(600)
            page.click("#accountBtn")
            page.wait_for_timeout(1200)
            page.screenshot(path=str(out / "the-account-panel.png"))
            # The panel is long and the Google card is at the bottom of
            # it, so the bottom of the panel is worth seeing as well.
            page.eval_on_selector(
                "#drawerBody", "el => { el.scrollTop = el.scrollHeight; }"
            )
            page.wait_for_timeout(400)
            page.screenshot(path=str(out / "the-google-accounts.png"))
        browser.close()

    print("wrote %s" % (out / "the-opening.png"))
    print("wrote %s" % (out / "the-login-panel.png"))
    if cookie:
        print("wrote %s" % (out / "the-account-panel.png"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
