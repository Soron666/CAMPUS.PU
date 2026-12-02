"""A classroom is more than one student.

The machine keeps an account for each student, and each account keeps
its own SIMS record, its own Google account and its own phone, so that
the assistant answers for whoever is signed in.

There was no way to *see* the other students, no way to add one, and
no way to switch to one -- the accounts were in the database and the
interface had never heard of them.

The account that was here first looks after the machine: it is the only
one that may add a student, switch to one or take one away.

Run:
    python run_tests.py
"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from campus_pu.accounts import AccountStore
from campus_pu.config import Settings


def settings_for(root: Path) -> Settings:
    settings = Settings.from_env(root=root)
    settings.accounts_db = root / "data" / "accounts.db"
    settings.accounts_key = root / "data" / "master.key"
    settings.phone_dir = root / "data" / "phone"
    return settings


class TestTheClassroom(unittest.TestCase):
    """Several students on one machine, and the one who looks after it."""

    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        from fastapi.testclient import TestClient

        from campus_pu.api.app import create_app

        self.client = TestClient(create_app(settings_for(self.root)))
        self.store = AccountStore(
            settings_for(self.root).accounts_db,
            master_key=settings_for(self.root).accounts_key,
        )

    def tearDown(self):
        self.store.close()

    def _sign_in(self, email: str, password: str = "hunter2hunter2") -> None:
        response = self.client.post("/login", json={"email": email, "password": password})
        self.assertEqual(response.status_code, 200)

    def _sign_up(self, name: str, email: str, password: str = "hunter2hunter2") -> None:
        response = self.client.post(
            "/signup", json={"name": name, "email": email, "password": password}
        )
        self.assertEqual(response.status_code, 200)

    # -- the list ------------------------------------------------------

    def test_the_list_shows_every_student(self):
        self._sign_up("Soron", "one@pu.edu.bd")
        self._sign_up("Arif", "two@pu.edu.bd")

        data = self.client.get("/me/accounts").json()
        emails = [person["email"] for person in data["accounts"]]
        self.assertIn("one@pu.edu.bd", emails)
        self.assertIn("two@pu.edu.bd", emails)

    def test_the_list_carries_no_secret(self):
        self._sign_up("Soron", "one@pu.edu.bd")
        person = self.client.get("/me/accounts").json()["accounts"][0]
        for key in person:
            self.assertNotIn("password", key)
            self.assertNotIn("secret", key)
            self.assertNotIn("token", key)
        self.assertNotIn("hunter2hunter2", str(person))

    # -- adding --------------------------------------------------------

    def test_the_owner_can_add_a_student(self):
        self._sign_up("Soron", "one@pu.edu.bd")
        response = self.client.post(
            "/me/accounts",
            json={
                "name": "Arif",
                "email": "two@pu.edu.bd",
                "password": "hunter2hunter2",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["user"]["email"], "two@pu.edu.bd")

    def test_the_new_student_is_signed_in(self):
        """The next thing to do is their SIMS login, and that needs them."""

        self._sign_up("Soron", "one@pu.edu.bd")
        self.client.post(
            "/me/accounts",
            json={
                "name": "Arif",
                "email": "two@pu.edu.bd",
                "password": "hunter2hunter2",
            },
        )
        me = self.client.get("/me").json()
        self.assertTrue(me["signed_in"])
        self.assertEqual(me["user"]["email"], "two@pu.edu.bd")

    def test_another_student_cannot_add_one(self):
        self._sign_up("Soron", "one@pu.edu.bd")
        self._sign_up("Arif", "two@pu.edu.bd")
        # Arif signs in, and he is not the one who was here first.
        self._sign_in("two@pu.edu.bd")
        response = self.client.post(
            "/me/accounts",
            json={
                "name": "Pritom",
                "email": "three@pu.edu.bd",
                "password": "hunter2hunter2",
            },
        )
        self.assertEqual(response.status_code, 403)

    # -- switching -----------------------------------------------------

    def test_the_owner_can_switch_to_a_student(self):
        self._sign_up("Soron", "one@pu.edu.bd")
        added = self.client.post(
            "/me/accounts",
            json={
                "name": "Arif",
                "email": "two@pu.edu.bd",
                "password": "hunter2hunter2",
            },
        ).json()
        student = added["user"]

        # Back to the owner, and then to the student.
        self._sign_in("one@pu.edu.bd")
        response = self.client.post(f"/me/accounts/{student['id']}/switch")
        self.assertEqual(response.status_code, 200)
        me = self.client.get("/me").json()
        self.assertEqual(me["user"]["email"], "two@pu.edu.bd")

    def test_a_student_cannot_switch_to_another(self):
        self._sign_up("Soron", "one@pu.edu.bd")
        added = self.client.post(
            "/me/accounts",
            json={
                "name": "Arif",
                "email": "two@pu.edu.bd",
                "password": "hunter2hunter2",
            },
        ).json()
        self._sign_in("two@pu.edu.bd")
        response = self.client.post(f"/me/accounts/{added['user']['id']}/switch")
        self.assertEqual(response.status_code, 403)

    # -- taking away ---------------------------------------------------

    def test_taking_a_student_away_takes_their_secrets_with_them(self):
        """Nothing of their SIMS password is left behind."""

        self._sign_up("Soron", "one@pu.edu.bd")
        student = self.client.post(
            "/me/accounts",
            json={
                "name": "Arif",
                "email": "two@pu.edu.bd",
                "password": "hunter2hunter2",
            },
        ).json()["user"]
        self.store.connect(
            self.store.get_user_by_email("two@pu.edu.bd"),
            "sims",
            secret="their-sims-password",
            account="two",
        )

        self._sign_in("one@pu.edu.bd")
        response = self.client.delete(f"/me/accounts/{student['id']}")
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(self.store.get_user_by_email("two@pu.edu.bd"))
        rows = self.store._connection.execute(
            "SELECT * FROM connectors WHERE user_id = ?", (student["id"],)
        ).fetchall()
        self.assertEqual(len(rows), 0)

    def test_the_owner_cannot_remove_itself(self):
        self._sign_up("Soron", "one@pu.edu.bd")
        me = self.client.get("/me").json()
        response = self.client.delete(f"/me/accounts/{me['user']['id']}")
        self.assertEqual(response.status_code, 400)


if __name__ == "__main__":
    unittest.main()
