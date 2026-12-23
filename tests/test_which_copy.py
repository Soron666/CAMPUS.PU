"""Which copy of CAMPUS.PU is this, and can the student sign in?

A student with more than one copy on the machine cannot tell them
apart from the page: the page is the same in all of them.  So the
service says where it lives, and a sign-in that fails says which copy
it failed on -- otherwise the student is told their password is wrong
for an address that is right on the copy where the account lives.
"""

from __future__ import annotations

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from campus_pu.config import Settings

try:
    from fastapi.testclient import TestClient

    HAS_CLIENT = True
except Exception:  # pragma: no cover - depends on the environment
    HAS_CLIENT = False


@unittest.skipUnless(HAS_CLIENT, "fastapi test client is not available")
class TestWhichCopyThisIs(unittest.TestCase):
    def setUp(self):
        self._tmp = TemporaryDirectory()
        self.root = Path(self._tmp.name)
        corpus = self.root / "corpus"
        corpus.mkdir()
        (corpus / "one.txt").write_text(
            "The library opens at nine in the morning.", encoding="utf-8"
        )
        self.settings = Settings.from_env(root=self.root)
        self.settings.embedding_backend = "hash"
        self.settings.llm_provider = "extractive"

        from campus_pu.api.app import create_app

        # The client is entered, so that the service's shutdown runs: the
        # account database is closed with the service, and a file that is
        # still open cannot be removed on Windows.
        self.client = TestClient(create_app(self.settings), base_url="http://localhost")
        self.client.__enter__()

    def tearDown(self):
        self.client.__exit__(None, None, None)
        self._tmp.cleanup()

    def test_the_service_says_where_it_lives(self):
        response = self.client.get("/api")
        self.assertEqual(response.status_code, 200)
        where = response.json()["where"]
        self.assertEqual(str(self.root), where["root"])
        self.assertIn("port", where)

    def test_a_sign_in_to_an_unknown_address_names_the_copy(self):
        response = self.client.post(
            "/login",
            json={"email": "nobody@pu.edu.bd", "password": "whatever123"},
        )
        self.assertEqual(response.status_code, 401)
        detail = response.json()["detail"]
        self.assertIn("different copy", detail)
        self.assertIn(str(self.root), detail)

    def test_an_account_can_be_made_and_signed_in_to(self):
        made = self.client.post(
            "/signup",
            json={
                "name": "Check",
                "email": "check@pu.edu.bd",
                "password": "hunter2hunter2",
            },
        )
        self.assertEqual(made.status_code, 200)
        self.assertEqual("check@pu.edu.bd", made.json()["user"]["email"])

        signed = self.client.post(
            "/login",
            json={"email": "check@pu.edu.bd", "password": "hunter2hunter2"},
        )
        self.assertEqual(signed.status_code, 200)
        self.assertEqual("check@pu.edu.bd", signed.json()["user"]["email"])

    def test_the_same_address_cannot_be_made_twice(self):
        first = self.client.post(
            "/signup",
            json={
                "name": "Check",
                "email": "check@pu.edu.bd",
                "password": "hunter2hunter2",
            },
        )
        self.assertEqual(first.status_code, 200)
        again = self.client.post(
            "/signup",
            json={
                "name": "Check",
                "email": "check@pu.edu.bd",
                "password": "hunter2hunter2",
            },
        )
        self.assertEqual(again.status_code, 400)
        self.assertIn(str(self.root), again.json()["detail"])


class TestTheCatStaysAboveTheChatBox(unittest.TestCase):
    """The cat's y is the top of her box, and the floor is where she stands.

    The lanes were placed at the floor *line*, which is her **feet** --
    and her y is the top of her box.  So a cat standing on the line had
    her whole body below the chat box, which is the one thing she must
    never be under.
    """

    def setUp(self):
        self.script = Path(__file__).resolve().parents[1] / "campus_pu" / "api" / "web" / "app.js"
        self.text = self.script.read_text(encoding="utf-8")

    def test_the_floor_is_her_feet_and_not_her_head(self):
        self.assertIn("floorY = floorTop - this.height", self.text)

    def test_the_note_reports_the_line_she_stands_on(self):
        self.assertIn("Math.round(L.floor.y + this.height)", self.text)


if __name__ == "__main__":
    unittest.main()
