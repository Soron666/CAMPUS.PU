"""A service that is exposed is behind a password.

On this machine the service listens on the loopback address and nothing
outside it can be reached, so ``/knowledge/upload``, ``/corrections``
and ``PUT /settings/llm`` ask for no sign-in and that is fine.

On a LAN or on a server it is not fine.  Anybody who can reach the
service can teach it something, correct it, or point it at another
model -- and the answers are the university's and the student's own.  So
a service that is exposed is exposed **behind a password**, and the
command refuses to expose one that has no password at all.

That is pinned here, because a gate that is not checked is a gate that
is not there:

* with no password, the service behaves exactly as it always has;
* with a password, every answer, every upload and every change to the
  settings is refused without it;
* the page, the files it loads and the health check are not, because
  without them there is nothing to ask the password with;
* the password is compared in constant time, and the cookie the browser
  is given is **not** the password;
* and the command will not expose the service without one.
"""

from __future__ import annotations

import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from campus_pu.api import access
from campus_pu.api.app import create_app
from campus_pu.config import Settings

ROOT = Path(__file__).resolve().parent.parent

PASSWORD = "the one that opens the door"


def _client(password: str = "") -> TestClient:
    """A client for a service, with or without a password."""

    settings = Settings.from_env()
    settings.access_password = password
    settings.warmup = False
    return TestClient(create_app(settings), base_url="http://localhost")


class TestTheServiceWithNoPassword(unittest.TestCase):
    """With no password the service is exactly what it was."""

    def setUp(self) -> None:
        self.client = _client()

    def test_the_endpoints_are_open(self):
        """Nothing changed for the student on this machine."""

        self.assertEqual(self.client.get("/health").status_code, 200)
        self.assertEqual(self.client.get("/api").status_code, 200)
        self.assertEqual(self.client.get("/").status_code, 200)

    def test_the_page_says_no_password_is_needed(self):
        """The page asks, and the answer is no."""

        data = self.client.get("/access").json()
        self.assertFalse(data["needed"])


class TestTheServiceBehindAPassword(unittest.TestCase):
    """With a password, everything is behind it."""

    def setUp(self) -> None:
        self.client = _client(PASSWORD)

    def test_the_page_says_a_password_is_needed(self):
        """The page is told, so it can ask."""

        data = self.client.get("/access").json()
        self.assertTrue(data["needed"])
        self.assertEqual(data["header"], access.HEADER)

    def test_a_browser_that_has_been_let_in_is_told_there_is_nothing_to_do(self):
        """The answer is about this request, not about the service.

        The page reloads after the password is given, and it must not
        ask for it again -- a browser that carries the cookie has been
        let in and is told so.
        """

        response = self.client.post("/access", headers={access.HEADER: PASSWORD})
        self.client.cookies.set(access.COOKIE, response.cookies.get(access.COOKIE))
        self.assertFalse(self.client.get("/access").json()["needed"])

    def test_a_browser_with_the_wrong_cookie_is_still_asked(self):
        """A cookie that is not the right one is not a key."""

        self.client.cookies.set(access.COOKIE, "not the token")
        self.assertTrue(self.client.get("/access").json()["needed"])

    def test_an_answer_is_refused_without_the_password(self):
        """The answer is the thing that matters."""

        response = self.client.post("/chat", json={"message": "what is the fee?"})
        self.assertEqual(response.status_code, 401)

    def test_an_upload_is_refused_without_the_password(self):
        """A document that anybody on the LAN could teach it."""

        response = self.client.post(
            "/knowledge/upload",
            files={"file": ("notes.txt", b"the library opens at nine", "text/plain")},
        )
        self.assertEqual(response.status_code, 401)

    def test_a_correction_is_refused_without_the_password(self):
        """A correction rewrites what the assistant believes."""

        response = self.client.post(
            "/corrections",
            json={"text": "the library opens at nine"},
        )
        self.assertEqual(response.status_code, 401)

    def test_the_settings_are_refused_without_the_password(self):
        """The model and the key are the machine's own."""

        response = self.client.put("/settings/llm", json={"api_key": "x"})
        self.assertEqual(response.status_code, 401)

    def test_a_sign_up_is_refused_without_the_password(self):
        """An account is somebody's own, and nobody else's."""

        response = self.client.post(
            "/signup",
            json={"name": "A", "email": "a@pu.edu.bd", "password": "something"},
        )
        self.assertEqual(response.status_code, 401)

    def test_the_answer_says_what_is_needed(self):
        """A refusal that does not say what to do is a dead end."""

        detail = self.client.post("/chat", json={"message": "hello"}).json()["detail"]
        self.assertIn(access.HEADER, detail)

    def test_the_password_in_the_header_lets_the_request_through(self):
        """A script carries the password in the header."""

        response = self.client.post(
            "/chat",
            json={"message": "hello"},
            headers={access.HEADER: PASSWORD},
        )
        self.assertNotEqual(response.status_code, 401)

    def test_a_wrong_password_is_refused(self):
        """And a wrong one is not let in."""

        response = self.client.post(
            "/chat",
            json={"message": "hello"},
            headers={access.HEADER: "not the password"},
        )
        self.assertEqual(response.status_code, 401)


class TestTheOpenPaths(unittest.TestCase):
    """The page and the health check are not behind the password."""

    def setUp(self) -> None:
        self.client = _client(PASSWORD)

    def test_the_page_loads(self):
        """There has to be something to ask the password with."""

        self.assertEqual(self.client.get("/").status_code, 200)

    def test_the_health_check_answers(self):
        """A monitoring check has to be able to ask whether it is alive."""

        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        self.assertIn("indexed", response.json())

    def test_the_static_files_load(self):
        """The page cannot be styled without them."""

        self.assertEqual(self.client.get("/static/app.js").status_code, 200)

    def test_the_door_itself_is_open(self):
        """The door cannot be behind the door."""

        self.assertEqual(self.client.get("/access").status_code, 200)

    def test_the_webhook_is_open(self):
        """Meta posts to it from the internet and cannot be given a password.

        It has its own check -- the handshake is refused unless the
        verification token matches -- so it is not an open door.
        """

        self.assertEqual(self.client.get("/whatsapp/webhook").status_code, 405)


class TestTheCookie(unittest.TestCase):
    """The browser is given a cookie, and the cookie is not the password."""

    def setUp(self) -> None:
        self.client = _client(PASSWORD)

    def test_the_right_password_gives_a_cookie(self):
        """One ask, and the browser is let in."""

        response = self.client.post("/access", headers={access.HEADER: PASSWORD})
        self.assertEqual(response.status_code, 204)
        self.assertIn(access.COOKIE, response.headers.get("set-cookie", ""))

    def test_a_wrong_password_gives_no_cookie(self):
        """And a wrong one is not let in."""

        response = self.client.post("/access", headers={access.HEADER: "wrong"})
        self.assertEqual(response.status_code, 401)
        self.assertNotIn(access.COOKIE, response.headers.get("set-cookie", ""))

    def test_the_cookie_is_not_the_password(self):
        """A cookie that carried the password would be a password on a
        piece of paper that everybody can pick up."""

        token = access.the_token_for(PASSWORD)
        self.assertNotEqual(token, PASSWORD)
        self.assertNotIn(PASSWORD, token)

    def test_the_cookie_lets_the_request_through(self):
        """The cookie is what the browser carries from then on."""

        response = self.client.post("/access", headers={access.HEADER: PASSWORD})
        cookie = response.cookies.get(access.COOKIE)
        self.assertIsNotNone(cookie)

        self.client.cookies.set(access.COOKIE, cookie)
        answer = self.client.post("/chat", json={"message": "hello"})
        self.assertNotEqual(answer.status_code, 401)

    def test_a_wrong_cookie_does_not(self):
        """A cookie that is not the right one is not a key."""

        self.client.cookies.set(access.COOKIE, "not the token")
        answer = self.client.post("/chat", json={"message": "hello"})
        self.assertEqual(answer.status_code, 401)


class TestTheComparisonIsInConstantTime(unittest.TestCase):
    """A password that is checked one character at a time leaks itself."""

    def test_the_comparison_is_not_a_string_equality(self):
        """It is not ``==`` and it is not ``in``."""

        import inspect

        source = inspect.getsource(access.password_is_right)
        self.assertIn("compare_digest", source)

    def test_a_wrong_password_is_wrong(self):
        """And it still says no."""

        self.assertFalse(access.password_is_right("wrong", PASSWORD))
        self.assertFalse(access.password_is_right("", PASSWORD))
        self.assertTrue(access.password_is_right(PASSWORD, PASSWORD))


class TestThePasswordIsNotWrittenDown(unittest.TestCase):
    """The password is a setting, and it is not printed anywhere."""

    def test_the_settings_do_not_print_it(self):
        """The dictionary a diagnostic would print says whether one is
        set, never what it is."""

        settings = Settings.from_env()
        settings.access_password = PASSWORD
        shown = settings.to_dict()
        self.assertEqual(shown["access_password"], "***")
        self.assertNotIn(PASSWORD, str(shown))

    def test_no_password_is_not_shown_as_one(self):
        """An empty password is not a masked password."""

        settings = Settings.from_env()
        settings.access_password = ""
        self.assertEqual(settings.to_dict()["access_password"], "")


class TestTheCommandRefusesToExposeTheService(unittest.TestCase):
    """The service cannot be put on a LAN without a password."""

    def setUp(self) -> None:
        from campus_pu import cli

        self.cli = cli

    def test_a_loopback_host_is_fine(self):
        """This machine only: nothing outside it can be reached."""

        settings = Settings.from_env()
        settings.access_password = ""
        self.assertEqual(self.cli._refuses_to_expose_without_a_password("127.0.0.1", settings), "")
        self.assertEqual(self.cli._refuses_to_expose_without_a_password("localhost", settings), "")

    def test_a_lan_address_is_refused(self):
        """This is the case the review was about."""

        settings = Settings.from_env()
        settings.access_password = ""
        reason = self.cli._refuses_to_expose_without_a_password("0.0.0.0", settings)
        self.assertNotEqual(reason, "")
        self.assertIn("CAMPUS_PU_ACCESS_PASSWORD", reason)

    def test_a_lan_address_with_a_password_is_allowed(self):
        """Behind a password, it is fine."""

        settings = Settings.from_env()
        settings.access_password = PASSWORD
        self.assertEqual(self.cli._refuses_to_expose_without_a_password("0.0.0.0", settings), "")

    def _without_starting_a_server(self, command, settings):
        """Run a command that would start a service, without starting one.

        The command is what refuses, so the test has to reach the
        refusal -- but a command that got past it would start a real
        service, and on Windows a second server on the same port takes
        the port away from the first one.  So the two calls that touch
        the machine are stubbed out, and the test says which of them
        was reached.
        """

        import argparse
        from unittest import mock

        started = []

        def _never(*args, **kwargs):
            started.append("started")
            raise AssertionError("the service was started")

        args = argparse.Namespace(host="0.0.0.0", port=8077, open=False)
        with mock.patch.object(self.cli, "_run_server", _never), mock.patch.object(
            self.cli, "_resolve_port", lambda host, port: (port, False)
        ):
            code = command(args, settings)
        return code, started

    def test_the_serve_command_refuses_and_says_why(self):
        """The command says what to do, not just that it said no."""

        settings = Settings.from_env()
        settings.access_password = ""
        code, started = self._without_starting_a_server(self.cli.cmd_serve, settings)
        self.assertEqual(code, 1)
        self.assertEqual(started, [], "the service was started anyway")

    def test_the_web_command_refuses_and_says_why(self):
        """The other command that starts the service refuses too."""

        settings = Settings.from_env()
        settings.access_password = ""
        code, started = self._without_starting_a_server(self.cli.cmd_web, settings)
        self.assertEqual(code, 1)
        self.assertEqual(started, [], "the service was started anyway")

    def test_a_service_on_this_machine_is_not_refused(self):
        """The student's own copy starts exactly as it always has."""

        settings = Settings.from_env()
        settings.access_password = ""
        self.assertEqual(self.cli._refuses_to_expose_without_a_password("127.0.0.1", settings), "")


if __name__ == "__main__":
    unittest.main()
