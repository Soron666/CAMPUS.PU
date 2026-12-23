"""The new surface: the chips, the memory, the suggestions, the announcements.

These are the tests that would have caught the one bug this session's
work really had: the record store is `accounts.store`, not `accounts`,
and a swallowed `AttributeError` made the chip rotation look like it
worked when it had never been kept.
"""

from __future__ import annotations

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from campus_pu.config import Settings
from campus_pu.corpus.pipeline import build_corpus

try:
    from fastapi.testclient import TestClient

    HAS_CLIENT = True
except Exception:  # pragma: no cover - depends on the environment
    HAS_CLIENT = False


@unittest.skipUnless(HAS_CLIENT, "fastapi test client is not available")
class TestTheNewSurface(unittest.TestCase):
    def setUp(self):
        # `ignore_cleanup_errors` because the service keeps the account
        # database open for as long as it runs, and Windows will not
        # delete a file that is still open.  The temporary directory is
        # the only thing that leaks, and it is empty of anything the
        # student would ever want.
        self._tmp = TemporaryDirectory(ignore_cleanup_errors=True)
        self.root = Path(self._tmp.name)
        corpus = self.root / "corpus"
        corpus.mkdir()
        (corpus / "calendar.txt").write_text(
            "The library opens at nine in the morning and closes at eight in the evening.",
            encoding="utf-8",
        )
        self.settings = Settings.from_env(root=self.root)
        self.settings.embedding_backend = "hash"
        self.settings.llm_provider = "extractive"
        build_corpus(self.settings)
        from campus_pu.api.app import create_app

        self.client = TestClient(create_app(self.settings), base_url="http://localhost")

    def tearDown(self):
        # The client is closed first: the service holds the account
        # database open, and Windows will not delete a file that is
        # still open.
        try:
            self.client.close()
        except Exception:  # noqa: BLE001 - the cleanup must still happen
            pass
        self._tmp.cleanup()

    def _sign_up(self):
        response = self.client.post(
            "/signup",
            json={
                "name": "Surface Check",
                "email": "surface-check@pu.edu.bd",
                "password": "hunter2hunter2",
            },
        )
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    # -- the chips --------------------------------------------------------

    def test_the_chips_are_offered(self):
        response = self.client.get("/api/suggestions")
        self.assertEqual(response.status_code, 200)
        chips = response.json()["chips"]
        self.assertTrue(chips)
        for chip in chips:
            self.assertIn("question", chip)
            self.assertIn("title", chip)

    def test_the_chips_are_the_student_s_own_tools_first(self):
        response = self.client.get("/api/suggestions")
        titles = [chip["title"] for chip in response.json()["chips"]]
        self.assertIn("Your CGPA", titles)
        self.assertIn("Missed work", titles)

    def test_the_chips_change(self):
        """The row must not be the same row twice.

        The rotation is kept with the account, so the second call has to
        start further along the pool.  It used to start at zero every
        time, because the record was written to the wrong object and
        the error was swallowed.
        """

        self._sign_up()
        first = [chip["title"] for chip in self.client.get("/api/suggestions").json()["chips"]]
        second = [chip["title"] for chip in self.client.get("/api/suggestions").json()["chips"]]
        self.assertNotEqual(
            first,
            second,
            "the chips did not change between two calls",
        )

    # -- the talking memory ------------------------------------------------

    def test_a_phrase_is_learned_and_read_back(self):
        self._sign_up()
        response = self.client.post(
            "/api/memory", json={"phrase": "hw", "expansion": "homework"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["expansion"], "homework")
        again = self.client.get("/api/memory").json()
        self.assertEqual(
            [phrase["phrase"] for phrase in again["phrases"]], ["hw"]
        )

    def test_a_phrase_without_a_meaning_is_refused(self):
        self._sign_up()
        response = self.client.post("/api/memory", json={"phrase": "hw"})
        self.assertEqual(response.status_code, 400)

    def test_the_memory_can_be_forgotten(self):
        self._sign_up()
        self.client.post("/api/memory", json={"phrase": "hw", "expansion": "homework"})
        response = self.client.delete("/api/memory")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.client.get("/api/memory").json()["phrases"], [])

    # -- a mistyped command -------------------------------------------------

    def test_a_mistyped_command_is_offered_the_real_one(self):
        response = self.client.post("/api/suggest", json={"text": "what is my cgp"})
        self.assertEqual(response.status_code, 200)
        alternatives = response.json()["alternatives"]
        self.assertTrue(alternatives)
        self.assertEqual(alternatives[0]["name"], "cgpa")

    def test_live_suggestions_fall_back_when_no_model_is_configured(self):
        response = self.client.post(
            "/api/suggest", json={"text": "what is my cgp", "live": True}
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["alternatives"][0]["name"], "cgpa")

    def test_a_question_that_is_not_a_command_gets_no_suggestion(self):
        response = self.client.post(
            "/api/suggest", json={"text": "what is the weather in dhaka today"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["alternatives"], [])

    # -- what PUPA has read --------------------------------------------------

    def test_pupa_says_what_she_has_read(self):
        self._sign_up()
        response = self.client.get("/api/pupa/announcements")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertIn("announcements", body)
        # Nothing is connected yet, so she must say so rather than
        # claiming to have read something.
        self.assertIn("nothing of yours", body["summary"])

    def test_pupa_says_it_twice_only_once(self):
        self._sign_up()
        first = self.client.get("/api/pupa/announcements").json()
        second = self.client.get("/api/pupa/announcements").json()
        # Nothing may be said twice: what the first poll said, the
        # second poll must not say again.  The second poll has found
        # nothing new, so it says nothing at all.
        said = [item["title"] for item in first["announcements"]]
        again = [item["title"] for item in second["announcements"]]
        self.assertEqual([title for title in again if title in said], [])
        self.assertEqual(second["announcements"], [])

    def test_pupa_status_is_one_line(self):
        self._sign_up()
        response = self.client.get("/api/pupa/status")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["summary"])

    # -- the commands ---------------------------------------------------------

    def test_the_cgpa_command_is_offered(self):
        commands = self.client.get("/api/commands").json()["commands"]
        names = [command["name"] for command in commands]
        self.assertIn("cgpa", names)
        cgpa = [command for command in commands if command["name"] == "cgpa"][0]
        self.assertIn("what is my cgpa", cgpa["phrases"])

    def test_the_help_is_served_without_an_account(self):
        response = self.client.post("/api/commands/run", json={"text": "help"})
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertTrue(body["matched"])
        self.assertIn("Presidency University", body["text"])
        # The help must mention what is new, or it is out of date.
        self.assertIn("CGPA", body["text"])
        self.assertIn("Your own words", body["text"])

    def test_a_command_about_the_record_needs_an_account(self):
        response = self.client.post("/api/commands/run", json={"text": "my cgpa"})
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertTrue(body["signed_out"])

    # -- Google ----------------------------------------------------------------

    def test_google_asks_for_an_address_and_a_password(self):
        self._sign_up()
        response = self.client.put(
            "/me/connectors/google", json={"account": "student@gmail.com"}
        )
        self.assertEqual(response.status_code, 400)
        detail = str(response.json().get("detail", "")).lower()
        self.assertIn("address", detail)
        self.assertIn("password", detail)
        # It must not ask for a client id or a client secret any more.
        self.assertNotIn("client id", detail)
        self.assertNotIn("client secret", detail)

    def test_google_is_reported_as_not_connected(self):
        self._sign_up()
        connectors = self.client.get("/me/connectors").json()["connectors"]
        self.assertFalse(connectors["google"]["connected"])
        # The details are only there when there is something to report;
        # what matters is that it does not claim to be signed in.
        self.assertFalse(connectors["google"].get("signed_in"))


if __name__ == "__main__":
    unittest.main()
