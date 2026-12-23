"""The browser sign-in, without opening a browser.

Every test here is **offline**.  The browser is a fake one and the
automation library is a fake module, so a test can never open a window
on the student's screen and can never reach Google.  A test that would
have reached Google is a test that could not be trusted to be
repeatable.

What is being kept honest here is the thing that was wrong the first
time: the browser the student sees has to be one that does not say it
is automated, and the refusal Google puts on the page has to be
recognised by the words Google actually writes.
"""

from __future__ import annotations

import pathlib
import sys
import time
import types
import unittest

from campus_pu.integrations import google_browser as browser_api
from campus_pu.integrations.google_session import GoogleAuthError


class FakePage:
    """A page, with the parts this module touches."""

    def __init__(self) -> None:
        self.url = "https://accounts.google.com/signin"
        self.default_timeout = 0

    def set_default_timeout(self, timeout: int) -> None:
        self.default_timeout = timeout


class FakeContext:
    def __init__(self) -> None:
        self.pages = [FakePage()]


class FakeBrowser:
    def __init__(self) -> None:
        self.contexts = [FakeContext()]
        self.closed = False

    def close(self) -> None:
        self.closed = True


class FakeProcess:
    """A browser process, without a browser."""

    def __init__(self, pid: int = 4242) -> None:
        self.pid = pid

    def wait(self, timeout=None) -> int:
        return 0


def _fake_playwright(monkeypatch_target) -> None:
    """Put a fake automation library in place of the real one.

    The library is imported inside :func:`sign_in`, so the fake goes
    into ``sys.modules`` where the import will find it.
    """

    class FakeChromium:
        def __init__(self) -> None:
            self.endpoint = None

        def connect_over_cdp(self, endpoint):
            self.endpoint = endpoint
            return FakeBrowser()

    class FakeDriver:
        def __init__(self) -> None:
            self.chromium = FakeChromium()

    class FakePlaywright:
        def __init__(self) -> None:
            self.driver = FakeDriver()

        def __enter__(self):
            return self.driver

        def __exit__(self, *args) -> bool:
            return False

    holder = FakePlaywright()

    def sync_playwright():
        return holder

    package = types.ModuleType("playwright")
    api = types.ModuleType("playwright.sync_api")
    api.sync_playwright = sync_playwright
    package.sync_api = api
    return {"package": package, "api": api, "holder": holder}


class TestTheWordsGoogleWrites(unittest.TestCase):
    """The refusal is read out of the page, so the page has to be read."""

    def test_the_browser_page_is_named_by_its_own_words(self):
        found = browser_api._refusal(
            "Couldn't sign you in\nThis browser or app may not be secure."
        )
        self.assertEqual(found, "blocked")

    def test_a_typographic_apostrophe_does_not_hide_the_refusal(self):
        # Google writes "Couldn't" with a typographic apostrophe.  A
        # marker with a straight one does not match it, and a refusal
        # that is not recognised is reported as "something went wrong".
        found = browser_api._refusal("Couldn’t find this account")
        self.assertEqual(found, "wrong_account")

    def test_the_wrong_password_page_is_named(self):
        found = browser_api._refusal("Wrong password. Try again")
        self.assertEqual(found, "wrong_password")

    def test_a_captcha_page_is_named_by_its_address(self):
        # The words of a captcha are inside a frame of their own, so
        # the address of the page is where the answer is.
        found = browser_api._refusal("", "https://accounts.google.com/sorry/index")
        self.assertEqual(found, "captcha")

    def test_a_second_factor_page_is_named_by_its_address(self):
        found = browser_api._refusal(
            "", "https://accounts.google.com/challenge/secondfactor"
        )
        self.assertEqual(found, "two_factor")

    def test_an_ordinary_page_is_not_a_refusal(self):
        self.assertIsNone(browser_api._refusal("Sign in\nEmail or phone", "https://x/"))


class TestTheSession(unittest.TestCase):
    """Only Google's own cookies, and one that says it is signed in."""

    def test_only_googles_cookies_are_kept(self):
        kept = browser_api._session_cookies(
            [
                {"name": "SID", "value": "a", "domain": ".google.com"},
                {"name": "other", "value": "b", "domain": ".example.com"},
            ]
        )
        self.assertEqual([cookie["name"] for cookie in kept], ["SID"])

    def test_a_session_needs_a_cookie_that_only_a_sign_in_carries(self):
        kept = browser_api._session_cookies(
            [{"name": "NID", "value": "a", "domain": ".google.com"}]
        )
        self.assertEqual(kept, [])


class TestTheBrowserIsTheStudentsOwn(unittest.TestCase):
    """The browser is started here, and says nothing about being a program."""

    def _opened(self):
        """Open the browser with fakes, and say what was run."""

        commands: list[list[str]] = []

        def fake_popen(command, **kwargs):
            commands.append(list(command))
            return FakeProcess()

        original_popen = browser_api.subprocess.Popen
        original_url = browser_api._debugger_url
        original_path = browser_api.chrome_path
        original_stop = browser_api._stop
        browser_api.subprocess.Popen = fake_popen
        browser_api._debugger_url = lambda port, deadline: "ws://127.0.0.1/x"
        browser_api.chrome_path = lambda: pathlib.Path("C:/chrome.exe")
        browser_api._stop = lambda process: None
        holder = _fake_playwright({})
        try:
            opened = browser_api._open_own_chrome(
                holder["holder"].driver, pathlib.Path("C:/profile")
            )
        finally:
            browser_api.subprocess.Popen = original_popen
            browser_api._debugger_url = original_url
            browser_api.chrome_path = original_path
            browser_api._stop = original_stop
        return opened, commands

    def test_the_browser_is_the_students_own_and_is_attached_to(self):
        opened, commands = self._opened()
        self.assertIsNotNone(opened)
        command = commands[0]
        self.assertEqual(command[0], str(pathlib.Path("C:/chrome.exe")))
        self.assertTrue(
            any(part.startswith("--remote-debugging-port=") for part in command),
            command,
        )
        self.assertTrue(
            any(
                part.startswith("--user-data-dir=") and part.endswith("profile")
                for part in command
            ),
            command,
        )

    def test_nothing_on_the_command_line_says_automated(self):
        _opened, commands = self._opened()
        command = " ".join(commands[0])
        # The switch that *announces* automation must not be there, and
        # the browser must not be headless.  The switch that hides the
        # announcement is the other way round, and it is wanted.
        self.assertNotIn("--enable-automation", command)
        self.assertNotIn("headless", command.lower())
        self.assertIn("--disable-blink-features=AutomationControlled", command)


class TestWhatTheSignInDoes(unittest.TestCase):
    """The decisions the sign-in makes, with a fake browser."""

    def setUp(self) -> None:
        self.holder = _fake_playwright({})
        self._saved = {
            "open": browser_api._open_own_chrome,
            "attempt": browser_api._attempt,
            "manually": browser_api._manually,
        }
        self._modules = dict(sys.modules)
        sys.modules["playwright"] = self.holder["package"]
        sys.modules["playwright.sync_api"] = self.holder["api"]

    def tearDown(self) -> None:
        browser_api._open_own_chrome = self._saved["open"]
        browser_api._attempt = self._saved["attempt"]
        browser_api._manually = self._saved["manually"]
        sys.modules.clear()
        sys.modules.update(self._modules)

    def test_a_refused_browser_is_tried_again_with_the_students_own_hands(self):
        browser_api._open_own_chrome = lambda driver, profile: (FakeBrowser(), None)
        browser_api._attempt = lambda *args: (None, "blocked")

        def manually(page, address, deadline, step):
            step("the student types it themselves")
            return browser_api.GoogleSession(email=address, cookies=[], signed_in=True), None

        browser_api._manually = manually
        session = browser_api.sign_in("student@example.com", "secret", timeout=30)
        self.assertTrue(session.signed_in)

    def test_a_wrong_password_is_reported_as_a_wrong_password(self):
        browser_api._open_own_chrome = lambda driver, profile: (FakeBrowser(), None)
        browser_api._attempt = lambda *args: (None, "wrong_password")
        with self.assertRaises(GoogleAuthError) as caught:
            browser_api.sign_in("student@example.com", "secret", timeout=30)
        self.assertEqual(caught.exception.reason, "wrong_password")
        self.assertNotIn("browser", str(caught.exception).lower())

    def test_every_refusal_says_something_of_its_own(self):
        reasons = [
            "wrong_password",
            "wrong_account",
            "two_factor",
            "captcha",
            "blocked",
            "unavailable",
            "unknown",
        ]
        messages = [browser_api._message_for(reason) for reason in reasons]
        self.assertEqual(len(set(messages)), len(reasons))
        for message in messages:
            self.assertTrue(message.strip())

    def test_an_address_and_a_password_are_both_needed(self):
        with self.assertRaises(GoogleAuthError):
            browser_api.sign_in("", "secret")
        with self.assertRaises(GoogleAuthError):
            browser_api.sign_in("student@example.com", "")


class TestThePanelRoute(unittest.TestCase):
    """The route the panel uses, exercised without a browser.

    The whole browser sign-in failed once because the helper that
    starts it lived outside the router and asked for a store that was
    inside it: a ``NameError`` at the moment the student pressed the
    button, and nothing failed loudly.  So the helper is called here,
    the way the router calls it, and what it writes down is checked.
    """

    def test_the_helper_can_reach_the_store_it_is_given(self):
        from campus_pu.api import accounts as accounts_api
        from campus_pu.integrations import google_browser as browser_api

        records: dict = {}

        class FakeStore:
            def set_record(self, user, name, value):
                records[name] = value

            def get_record(self, user, name):
                return records.get(name, {})

            def connect(self, user, name, secret="", account="", extra=None):
                records["connected"] = {"name": name, "account": account}

        class FakeUser:
            user_id = 1

        saved = browser_api.sign_in

        def fake_sign_in(email, password, **kwargs):
            steps = kwargs.get("on_step")
            if steps is not None:
                steps("the window is open")
            return browser_api.GoogleSession(email=email, cookies=[], signed_in=True)

        browser_api.sign_in = fake_sign_in
        try:
            started = accounts_api._start_browser_sign_in(
                FakeUser(), "student@example.com", "secret", FakeStore()
            )
            self.assertTrue(started)
            for _ in range(100):
                if records.get("google_signin", {}).get("status") in (
                    "signed_in",
                    "failed",
                ):
                    break
                time.sleep(0.05)
        finally:
            browser_api.sign_in = saved

        self.assertEqual(records.get("google_signin", {}).get("status"), "signed_in")
        self.assertEqual(records.get("connected", {}).get("account"), "student@example.com")


class TestThePanelSeesTheSignIn(unittest.TestCase):
    """The panel has to be able to say what the window is doing.

    The sign-in record used to be attached to the Google connector only
    when Google was **already connected** -- which is exactly the one
    moment it was never wanted: a sign-in that is going on, or that
    failed, is a sign-in of a connector that is not connected yet.
    """

    def setUp(self) -> None:
        from tempfile import TemporaryDirectory

        from campus_pu.api.app import create_app
        from campus_pu.config import Settings
        from campus_pu.corpus.pipeline import build_corpus

        try:
            from fastapi.testclient import TestClient
        except Exception:  # pragma: no cover - depends on the environment
            self.skipTest("fastapi test client is not available")

        self._tmp = TemporaryDirectory(ignore_cleanup_errors=True)
        self.root = pathlib.Path(self._tmp.name)
        corpus = self.root / "corpus"
        corpus.mkdir()
        (corpus / "note.txt").write_text("The library opens at nine.", encoding="utf-8")
        self.settings = Settings.from_env(root=self.root)
        self.settings.embedding_backend = "hash"
        self.settings.llm_provider = "extractive"
        build_corpus(self.settings)
        self.client = TestClient(create_app(self.settings), base_url="http://localhost")

    def tearDown(self) -> None:
        try:
            self.client.close()
        except Exception:  # noqa: BLE001 - the cleanup must still happen
            pass
        self._tmp.cleanup()

    def _signed_in(self):
        response = self.client.post(
            "/signup",
            json={
                "name": "Panel",
                "email": "panel@pu.edu.bd",
                "password": "hunter2hunter2",
            },
        )
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()["user"]

    def test_the_sign_in_is_visible_while_google_is_not_connected(self):
        user = self._signed_in()
        response = self.client.get("/me/connectors")
        self.assertEqual(response.status_code, 200, response.text)
        google = response.json()["connectors"]["google"]
        self.assertFalse(google.get("connected"))
        self.assertIn("signin", google)
        self.assertEqual(google["signin"]["status"], "")

    def test_a_running_sign_in_is_read_by_the_panel(self):
        from campus_pu.accounts import AccountStore

        user = self._signed_in()
        # The record is written the way the sign-in thread writes it:
        # into the account store, in the user's own row.
        store = AccountStore(
            pathlib.Path(self.settings.accounts_db),
            master_key=pathlib.Path(self.settings.accounts_key),
        )
        account = store.get_user(int(user["id"]))
        store.set_record(
            account,
            "google_signin",
            {"status": "running", "step": "typing the password"},
        )
        store.close()
        response = self.client.get("/me/connectors")
        google = response.json()["connectors"]["google"]
        self.assertEqual(google["signin"]["status"], "running")
        self.assertEqual(google["signin"]["step"], "typing the password")


if __name__ == "__main__":
    unittest.main()
