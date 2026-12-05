"""A connection that says nothing is not a connection.

The SIMS card showed a green badge and the words "password saved".  The
badge said the credentials were saved, and nothing else: not when the
record was last read, not how much came back, and not why it failed
when it failed.

So:

* the sign-in is the form's own sign-in -- the hidden fields the form
  carries are read and sent back with it, because a post without them
  is not the post the form makes;
* the record is read when the connector is connected;
* what came back is kept beside the connection;
* and the card says it, with a button that reads the record now.
"""

from __future__ import annotations

import http.server
import tempfile
import threading
import unittest
import urllib.parse
from pathlib import Path

from campus_pu.accounts import AccountStore
from campus_pu.api.accounts import _sims_state, _the_state_of_a_read
from campus_pu.integrations.sims import (
    SimsAuthError,
    SimsError,
    SimsSession,
    _hidden_fields,
)
from campus_pu.personal import PersonalResolver

LOGIN_FORM = """
<html><body>
<form action="/users/login" method="post">
  <input type="hidden" name="_Token[key]" value="abc123">
  <input type="hidden" name="_Token[fields]" value="username">
  <input type="hidden" name="_method" value="POST">
  <input name="data[User][username]" type="text">
  <input name="data[User][password]" type="password">
</form>
</body></html>
"""

STUDENT_AREA = "<html><body>Student Section / Logout</body></html>"


class TokenSims(http.server.BaseHTTPRequestHandler):
    """A SIMS that only accepts the sign-in the form makes."""

    def log_message(self, *_: object) -> None:
        """The test does not need the log."""

    def _send(self, body: str, cookie: str = "") -> None:
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        if cookie:
            self.send_header("Set-Cookie", cookie)
        self.end_headers()
        self.wfile.write(body.encode())

    def do_GET(self) -> None:
        if self.path == "/users/login":
            return self._send(LOGIN_FORM)
        if "sid=ok" in (self.headers.get("Cookie") or ""):
            return self._send(STUDENT_AREA)
        self._send(LOGIN_FORM)

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(length).decode("utf-8")
        fields = urllib.parse.parse_qs(body)
        token = (fields.get("_Token[key]") or [""])[0]
        if token != "abc123":
            # The form's own token is not there: the sign-in is refused,
            # and the page that comes back is the login form again.
            return self._send(LOGIN_FORM)
        self._send(STUDENT_AREA, cookie="sid=ok; Path=/")


class TestTheSignInIsTheFormsOwnSignIn(unittest.TestCase):
    """The hidden fields of the form are read and sent back."""

    def test_the_hidden_fields_are_found(self):
        fields = _hidden_fields(LOGIN_FORM)
        self.assertEqual(fields.get("_Token[key]"), "abc123")
        self.assertEqual(fields.get("_Token[fields]"), "username")
        self.assertEqual(fields.get("_method"), "POST")

    def test_the_fields_that_are_not_hidden_are_not_sent(self):
        fields = _hidden_fields(LOGIN_FORM)
        self.assertNotIn("data[User][username]", fields)
        self.assertNotIn("data[User][password]", fields)

    def test_a_form_with_no_hidden_fields_gives_nothing(self):
        self.assertEqual(_hidden_fields("<form><input name='x'></form>"), {})

    def test_the_sign_in_sends_the_forms_own_token(self):
        server = http.server.HTTPServer(("127.0.0.1", 0), TokenSims)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            session = SimsSession(
                username="u", base_url=f"http://127.0.0.1:{server.server_port}"
            )
            session.login("pw")
        finally:
            server.shutdown()
        self.assertIn("Student Section", session._landing)


class TestWhatWasReadIsKept(unittest.TestCase):
    """The state of the last read is kept beside the connection."""

    def setUp(self) -> None:
        folder = Path(tempfile.mkdtemp())
        self.store = AccountStore(folder / "accounts.db", master_key=folder / "master.key")
        self.user = self.store.create_user(
            name="Soron", email="s@pu.edu.bd", password="hunter2hunter2"
        )
        self.store.connect(self.user, "sims", secret="pw", account="u")

    def tearDown(self) -> None:
        self.store.close()

    def test_the_secret_and_the_day_are_not_touched(self):
        before = self.store.connector_for(self.user, "sims")
        self.store.set_connector_extra(
            self.user, "sims", {"last_fetched_at": 123.0, "facts_read": 42}
        )
        after = self.store.connector_for(self.user, "sims")
        self.assertEqual(after["secret"], before["secret"])
        self.assertEqual(after["account"], before["account"])
        self.assertEqual(after["connected_at"], before["connected_at"])

    def test_what_was_read_is_kept(self):
        self.store.set_connector_extra(
            self.user, "sims", {"last_fetched_at": 123.0, "facts_read": 42}
        )
        kept = self.store.connector_for(self.user, "sims")
        self.assertEqual(kept["extra"]["facts_read"], 42)
        self.assertEqual(kept["extra"]["last_fetched_at"], 123.0)

    def test_the_state_says_what_is_known(self):
        self.assertEqual(_sims_state({})["state"], "not read yet")
        read = _sims_state(
            {"last_fetched_at": 123.0, "facts_read": 42, "read_ok": True}
        )
        self.assertEqual(read["state"], "read, 42 records")
        failed = _sims_state(
            {
                "last_fetched_at": 123.0,
                "facts_read": 0,
                "last_error": "SIMS did not accept those credentials.",
            }
        )
        self.assertEqual(failed["state"], "the last read failed")
        self.assertIn("did not accept", failed["last_error"])

    def test_a_read_with_records_and_one_failing_page_is_not_a_failure(self):
        # Ninety-three records and one page that timed out is a read
        # with a problem in it, not a failed read.
        read = _sims_state(
            {
                "last_fetched_at": 123.0,
                "facts_read": 93,
                "last_error": "attendance (/students/attendance): SIMS did not answer in time",
            }
        )
        self.assertEqual(read["state"], "read, 93 records")
        self.assertIn("did not answer in time", read["last_error"])

    def test_a_read_is_kept_with_the_time_it_happened(self):
        state = _the_state_of_a_read({"ok": True, "facts": 7, "pages": 3, "error": ""})
        self.assertGreater(state["last_fetched_at"], 0)
        self.assertEqual(state["facts_read"], 7)
        self.assertEqual(state["pages_read"], 3)
        self.assertEqual(state["last_error"], "")
        self.assertTrue(state["read_ok"])

    def test_a_failed_read_is_kept_with_the_reason(self):
        state = _the_state_of_a_read(
            {"ok": False, "facts": 0, "pages": 0, "error": "SIMS login failed"}
        )
        self.assertFalse(state["read_ok"])
        self.assertEqual(state["last_error"], "SIMS login failed")


class TestTheReasonIsSaid(unittest.TestCase):
    """A failed read says what went wrong, in the reader's own words."""

    def setUp(self) -> None:
        folder = Path(tempfile.mkdtemp())
        self.store = AccountStore(folder / "accounts.db", master_key=folder / "master.key")
        self.user = self.store.create_user(
            name="Soron", email="s@pu.edu.bd", password="hunter2hunter2"
        )
        self.store.connect(self.user, "sims", secret="pw", account="u")

    def tearDown(self) -> None:
        self.store.close()

    def _notes(self, fetch) -> str:
        resolver = PersonalResolver(
            account_store=self.store, user=self.user, fetch_sims=fetch
        )
        context = resolver.collect("what is my cgpa?")
        return " ".join(context.notes)

    def test_a_sign_in_that_failed_says_so(self):
        def fetch(credentials):
            raise SimsAuthError("SIMS did not accept that username and password")

        notes = self._notes(fetch)
        self.assertIn("did not accept", notes)
        self.assertNotIn("SIMS signed in", notes)

    def test_a_page_that_is_not_there_says_so(self):
        def fetch(credentials):
            return {
                "facts": [],
                "errors": ["attendance (x): SIMS has no page at this address"],
                "links": [],
            }

        notes = self._notes(fetch)
        self.assertIn("no page at this address", notes)

    def test_a_record_that_cannot_be_reached_says_so(self):
        def fetch(credentials):
            raise SimsError("SIMS could not be reached: the connection was refused")

        notes = self._notes(fetch)
        self.assertIn("could not be reached", notes)
        self.assertNotIn("SIMS signed in", notes)


if __name__ == "__main__":
    unittest.main()
