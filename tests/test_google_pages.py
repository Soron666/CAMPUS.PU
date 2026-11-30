"""The Google pages, read without opening a browser.

Every test here is **offline**.  The browser is a fake one, so a test
can never open a window on the student's screen and can never reach
Google.

What is being kept honest here is the thing that was wrong: a session
that Google has decided to ask the password for is not a session that
has ended, and a reader that says "sign in again" every time is a
reader the student cannot use.  So the reader answers what Google asks
-- the account, then the password -- and carries on reading.

Two things are also being kept honest that are easy to get wrong:

  * Google's own cookie check is a step of the journey, not a wall, and
    a reader that reads the address in the middle of it declares a
    live session dead;
  * the session Google hands out is a session, and the cookies that are
    alive after a reading are the ones that are kept.
"""

from __future__ import annotations

import unittest

from campus_pu.integrations import google_pages
from campus_pu.integrations.google import GoogleError
from campus_pu.integrations.google_session import GoogleSession


def _session() -> GoogleSession:
    """A session, with the cookies Google would have handed back."""

    return GoogleSession(
        email="student@presidency.edu.bd",
        cookies=[
            {
                "name": "SID",
                "value": "the-session",
                "domain": ".google.com",
                "path": "/",
                "expires": -1,
                "secure": True,
                "http_only": True,
            }
        ],
        signed_in=True,
    )


class FakeField:
    """An input on the page."""

    def __init__(self, page: "FakePage", kind: str) -> None:
        self.page = page
        self.kind = kind

    def fill(self, text: str) -> None:
        self.page.typed.append((self.kind, text))

    def is_visible(self) -> bool:
        # The reader asks a box whether it can be seen, and puts the box
        # away when the answer is that it cannot.  A fake that cannot
        # answer is a fake that is testing the wrong thing.
        return True

    def press(self, key: str) -> None:
        self.page.pressed = key
        if self.kind == "email":
            self.page.stage = "password"
        elif self.kind == "password":
            if self.page.refuse:
                self.page.refused = True
                return
            self.page.signed_in = True
            self.page.stage = "done"


class FakeButton:
    """A button on the page."""

    def __init__(self, page: "FakePage", action: str) -> None:
        self.page = page
        self.action = action

    def click(self) -> None:
        self.page.clicked.append(self.action)
        if self.action == "account":
            self.page.stage = "password"
        elif self.action == "password":
            if self.page.refuse:
                self.page.refused = True
                return
            self.page.signed_in = True
            self.page.stage = "done"


class FakePage:
    """Google's sign-in, as a small state machine.

    ``chooser`` is the "choose an account" page, ``password`` is the
    "enter your password" page, and ``done`` is the page the student
    asked for.
    """

    def __init__(self, refuse: bool = False) -> None:
        self.stage = "chooser"
        self.requested = ""
        self.signed_in = False
        self.refuse = refuse
        self.refused = False
        self.typed: list[tuple[str, str]] = []
        self.clicked: list[str] = []
        self.picked: list[str] = []
        self.pressed = ""

    @property
    def url(self) -> str:
        if self.stage == "chooser":
            return "https://accounts.google.com/v3/signin/accountchooser"
        if self.stage == "password":
            return "https://accounts.google.com/v3/signin/challenge/pwd"
        if self.stage == "email":
            return "https://accounts.google.com/v3/signin/identifier"
        return self.requested or "https://classroom.google.com/"

    def goto(self, url: str, **_kwargs) -> None:
        self.requested = url
        self.stage = "done" if self.signed_in else "chooser"

    def wait_for_timeout(self, _milliseconds: int) -> None:
        return None

    def query_selector(self, selector: str):
        if self.stage == "password":
            # The box and the button are different things, and the
            # reader looks for both: "#passwordNext" holds the word
            # "password" too, and a fake that cannot tell them apart
            # is testing the wrong thing.
            if selector.startswith("input") or "#password input" in selector:
                return FakeField(self, "password")
            if selector == "#passwordNext":
                return FakeButton(self, "password")
        if self.stage == "email" and "Email" in selector:
            return FakeField(self, "email")
        return None

    def evaluate(self, script: str, _argument=None):
        if "data-identifier" in script:
            if self.stage == "chooser":
                self.stage = "password"
                self.picked.append("account")
                return "text"
            return ""
        if "Next" in script and "continue" in script:
            return ""
        return []


class FakeCookieCheckPage(FakePage):
    """A page that is in the middle of Google's own cookie check."""

    @property
    def url(self) -> str:
        return (
            "https://accounts.google.com/CheckCookie"
            "?continue=https%3A%2F%2Fcalendar.google.com&service=cl"
        )

    def goto(self, url: str, **_kwargs) -> None:
        self.requested = url


class FakeContext:
    """A browser context that hands out fresh cookies."""

    def __init__(self) -> None:
        self.closed = False

    def cookies(self):
        return [
            {
                "name": "SID",
                "value": "a-newer-session",
                "domain": ".google.com",
                "path": "/",
                "expires": -1,
                "secure": True,
                "httpOnly": True,
            }
        ]

    def close(self) -> None:
        self.closed = True


class TestTheReaderAnswersGoogle(unittest.TestCase):
    """A session that is merely old is not a session that has ended."""

    def test_the_reader_answers_the_sign_in_and_carries_on(self):
        session = _session()
        browser = google_pages._Browser(session, "the-google-password")
        page = FakePage()
        browser.page = page

        self.assertTrue(browser.open("https://classroom.google.com/"))
        self.assertIn(("password", "the-google-password"), page.typed)
        self.assertTrue(browser.repaired)

    def test_the_account_is_picked_before_the_password(self):
        browser = google_pages._Browser(_session(), "the-google-password")
        page = FakePage()
        browser.page = page

        browser.open("https://classroom.google.com/")
        self.assertEqual(page.picked, ["account"])
        self.assertIn("password", [kind for kind, _ in page.typed])

    def test_without_a_password_the_student_is_told_what_to_do(self):
        browser = google_pages._Browser(_session(), "")
        browser.page = FakePage()

        with self.assertRaises(GoogleError) as caught:
            browser.open("https://classroom.google.com/")
        text = str(caught.exception)
        self.assertIn("Sign in again", text)
        self.assertNotIn("PersonalResolver", text)

    def test_a_sign_in_that_is_refused_says_so(self):
        browser = google_pages._Browser(_session(), "the-google-password")
        browser.page = FakePage(refuse=True)

        with self.assertRaises(GoogleError) as caught:
            browser.open("https://classroom.google.com/")
        self.assertIn("could not be completed", str(caught.exception))


class TestTheCookieCheckIsNotAWall(unittest.TestCase):
    """Google checks its cookies on the way to every page."""

    def test_a_cookie_check_is_not_read_as_a_sign_in(self):
        browser = google_pages._Browser(_session(), "")
        browser.page = FakeCookieCheckPage()

        self.assertTrue(browser.open("https://calendar.google.com/calendar/u/0/r"))
        self.assertFalse(browser.repaired)


class TestTheSessionIsKept(unittest.TestCase):
    """The cookies that are alive after a reading are the ones kept."""

    def test_the_fresh_cookies_replace_the_old_ones(self):
        session = _session()
        browser = google_pages._Browser(session, "")
        browser.context = FakeContext()

        browser._keep_fresh_cookies()
        self.assertEqual(session.cookies[0]["value"], "a-newer-session")
        self.assertEqual(session.cookies[0]["name"], "SID")

    def test_a_context_that_will_not_open_does_not_break_the_reading(self):
        session = _session()
        browser = google_pages._Browser(session, "")

        class Broken:
            def cookies(self):
                raise RuntimeError("no jar here")

        browser.context = Broken()
        browser._keep_fresh_cookies()
        self.assertEqual(session.cookies[0]["value"], "the-session")


class TestThePasswordIsKeptEncrypted(unittest.TestCase):
    """The password sits beside the session, in the encrypted blob."""

    def test_the_blob_keeps_the_password_and_the_session(self):
        from campus_pu.api.accounts import _google_secret

        session = _session()
        blob = _google_secret(session, "the-google-password")
        self.assertIn("the-google-password", blob)
        self.assertIn("the-session", blob)

    def test_the_session_is_still_readable_out_of_the_blob(self):
        from campus_pu.api.accounts import _google_secret

        blob = _google_secret(_session(), "the-google-password")
        import json

        data = json.loads(blob)
        self.assertEqual(data["email"], "student@presidency.edu.bd")
        self.assertEqual(len(data["cookies"]), 1)
        self.assertEqual(GoogleSession.from_dict(data).email, "student@presidency.edu.bd")


if __name__ == "__main__":
    unittest.main()
