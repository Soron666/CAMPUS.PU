"""A fake SIMS sign-in, and then a question about the attendance.

The second of the three end-to-end tests.  The first uploads a PDF and
asks about it; the third deletes a chat and reloads.

What is walked here is the whole road: the student signs in to a SIMS
that only accepts the sign-in the form makes, the record is read, the
attendance comes back as facts, and a question about the attendance is
answered out of them -- with the student's own record named as the
source, and not with the university's documents.

The SIMS of the test's own making is a real HTTP server on a real
port, and the service is pointed at it the way a deployment would point
it at its own: the address is a setting.
"""

from __future__ import annotations

import http.server
import tempfile
import threading
import unittest
import urllib.parse
from pathlib import Path

from campus_pu.config import Settings

try:
    from fastapi.testclient import TestClient

    HAS_CLIENT = True
except Exception:  # pragma: no cover - depends on the environment
    HAS_CLIENT = False


#: The token the form carries.  It is written without an apostrophe on
#: purpose: the reader of a hidden field stops at a quote of either
#: kind, so a token with one in it would be read short.
TOKEN = "the-forms-own-token"

LOGIN_FORM = """
<html><body>
<form action="/users/login" method="post">
  <input type="hidden" name="_Token[key]" value="%s">
  <input type="hidden" name="_method" value="POST">
  <input name="data[User][username]" type="text">
  <input name="data[User][password]" type="password">
</form>
</body></html>
""" % TOKEN

STUDENT_AREA = """
<html><body>
<nav>
  <a href="/students/profile">Profile</a>
  <a href="/students/registeredCourses">Registered Courses</a>
  <a href="/students/classSchedule">Class Schedule</a>
  <a href="/students/semesterTransactions">Semester Statement</a>
</nav>
<p>Logout</p>
</body></html>
"""

PROFILE_PAGE = """
<html><body>
<table>
  <tr><td>Name</td><td>Rumana Haque</td></tr>
  <tr><td>Student ID</td><td>241000001</td></tr>
</table>
</body></html>
"""

ATTENDANCE_PAGE = """
<html><body>
<h1>Attendance</h1>
<table>
  <tr><td>Course</td><td>Present</td><td>Total</td><td>Attendance</td></tr>
  <tr><td>CSE403</td><td>27</td><td>30</td><td>90%</td></tr>
  <tr><td>CSE405</td><td>24</td><td>30</td><td>80%</td></tr>
</table>
</body></html>
"""

#: What the reader makes of the two pages: one fact for the profile --
#: the first row of a table is its heading -- and one for each course.
FACTS_READ = 3


class FakeSims(http.server.BaseHTTPRequestHandler):
    """A SIMS that only accepts the sign-in the form makes."""

    def log_message(self, *_: object) -> None:
        """The test does not need the log."""

    def _send(self, body: str, status: int = 200, cookie: str = "") -> None:
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        if cookie:
            self.send_header("Set-Cookie", cookie)
        self.end_headers()
        self.wfile.write(body.encode("utf-8"))

    def do_GET(self) -> None:
        if self.path == "/users/login":
            return self._send(LOGIN_FORM)
        if "sid=ok" not in (self.headers.get("Cookie") or ""):
            # Not signed in: the login form comes back, as it would.
            return self._send(LOGIN_FORM)
        if self.path == "/students/attendance":
            return self._send(ATTENDANCE_PAGE)
        if self.path == "/students/profile":
            return self._send(PROFILE_PAGE)
        # The other pages are not there, and the reader is told so.
        self._send("<html><body>Not found</body></html>", status=404)

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(length).decode("utf-8")
        fields = urllib.parse.parse_qs(body)
        token = (fields.get("_Token[key]") or [""])[0]
        if token != TOKEN:
            # The form's own token is not there: the sign-in is refused,
            # and the page that comes back is the login form again.
            return self._send(LOGIN_FORM)
        self._send(STUDENT_AREA, cookie="sid=ok; Path=/")


@unittest.skipUnless(HAS_CLIENT, "fastapi test client is not available")
class TestTheAttendanceIsAnswered(unittest.TestCase):
    """Sign in to a SIMS, ask about the attendance, and get the record."""

    def setUp(self) -> None:
        from campus_pu.corpus.pipeline import build_corpus

        self.server = http.server.HTTPServer(("127.0.0.1", 0), FakeSims)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        # The clean-ups run in the reverse order, so the server is
        # stopped first and the socket is closed last.
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self._tmp.cleanup)
        root = Path(self._tmp.name)
        corpus = root / "corpus"
        corpus.mkdir()
        (corpus / "library.txt").write_text(
            "The library opens at nine in the morning.", encoding="utf-8"
        )

        self.settings = Settings.from_env(root=root)
        self.settings.embedding_backend = "hash"
        self.settings.llm_provider = "extractive"
        # **The SIMS of the test's own making.**  The address is a
        # setting, so the service is pointed at it the way a deployment
        # would point it at its own.
        self.settings.sims_base_url = "http://127.0.0.1:%d" % self.server.server_port
        build_corpus(self.settings)

        from campus_pu.api.app import create_app

        self.client = TestClient(create_app(self.settings), base_url="http://localhost")
        self.email = "soron@student.presidency.edu.bd"
        made = self.client.post(
            "/signup",
            json={"name": "Soron", "email": self.email, "password": "hunter2hunter2"},
        )
        self.assertEqual(made.status_code, 200, made.text)

    def _connect_sims(self):
        return self.client.put(
            "/me/connectors/sims",
            json={
                "account": "241000001",
                "secret": "the-sims-password",
                "verify": True,
            },
        )

    def _ask(self, question: str):
        return self.client.post("/ask", json={"question": question})

    # -- the road --------------------------------------------------------

    def test_the_sign_in_is_accepted_and_the_record_is_read(self):
        """The connection says what it read, not only that it is there."""

        connected = self._connect_sims()
        self.assertEqual(connected.status_code, 200, connected.text)
        state = connected.json()["connectors"]["sims"]
        self.assertTrue(state["connected"])
        self.assertEqual(state["state"], "read, %d records" % FACTS_READ)
        self.assertTrue(state["read_ok"])

    def test_the_pages_that_are_not_there_are_named(self):
        """The record was read; the pages that were not there are said.

        The fake SIMS has an attendance page and a profile and nothing
        else, and a read that brought back the two is a read -- with a
        problem in it, not a failed one.  So the reason names the pages
        that were missing and not the sign-in.
        """

        state = self._connect_sims().json()["connectors"]["sims"]
        self.assertIn("results", state["last_error"])
        self.assertNotIn("attendance", state["last_error"])
        self.assertNotIn("did not accept", state["last_error"])

    def test_a_question_about_the_attendance_is_answered_from_the_record(self):
        """The answer carries the attendance, and says where it is from."""

        self._connect_sims()
        answered = self._ask("what is my attendance?")
        self.assertEqual(answered.status_code, 200, answered.text)
        body = answered.json()

        self.assertTrue(body["personal"], "the answer did not come from the student's own record")
        self.assertIn("90%", body["answer"])
        self.assertIn("80%", body["answer"])

    def test_the_source_is_the_students_own_record(self):
        """A citation that points at the record, and not at the corpus."""

        self._connect_sims()
        body = self._ask("what is my attendance?").json()
        sources = body.get("sources") or []
        self.assertTrue(sources, "the answer had no source at all")
        self.assertTrue(
            any("SIMS" in str(source.get("document", "")) for source in sources),
            "the source was not the student's own record: %s" % sources,
        )

    def test_the_answer_is_not_a_refusal(self):
        """The record holds the answer, so it is not refused."""

        self._connect_sims()
        body = self._ask("what is my attendance?").json()
        self.assertFalse(body["refused"], body.get("refusal_reason"))

    def test_a_question_that_is_not_about_the_student_is_not_answered_from_the_record(self):
        """The record is the student's own; it is not the answer to everything."""

        self._connect_sims()
        body = self._ask("when does the library open?").json()
        self.assertNotIn("90%", body["answer"])


if __name__ == "__main__":
    unittest.main()
