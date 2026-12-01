"""A connection belongs to the student, and it stays.

The student connected Google in one copy of CAMPUS.PU and opened
another one, and the connection was gone -- so they connected it
again.  Seven copies, seven account databases, and the same student
connecting the same services over and over.

So the accounts live in **one place on the machine** now, shared by
every copy, and the accounts of an older copy are brought there when
it starts.

And the plain promise is kept, and tested here: a connection belongs
to the student who made it, and it is still there after the service
has been restarted.
"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from campus_pu.accounts import AccountStore, migrate_accounts
from campus_pu.config import Settings, shared_accounts_dir
from campus_pu.llm_settings import migrate_saved_key, save_key, saved_key


def make_store(directory: Path, name: str = "accounts.db") -> AccountStore:
    return AccountStore(
        directory / name,
        master_key=directory / "master.key",
    )


class TestTheAccountsLiveInOnePlace(unittest.TestCase):
    def test_the_default_is_not_inside_the_project(self):
        """A copy that is thrown away must not take the account with it."""

        settings = Settings()
        self.assertEqual(settings.accounts_db.parent, shared_accounts_dir())
        self.assertNotEqual(settings.accounts_db.parent, settings.root / "data")
        self.assertEqual(settings.accounts_key.parent, shared_accounts_dir())

    def test_the_place_can_be_moved(self):
        import os

        with tempfile.TemporaryDirectory() as tmp:
            os.environ["CAMPUS_PU_ACCOUNTS_DIR"] = tmp
            try:
                self.assertEqual(shared_accounts_dir(), Path(tmp))
            finally:
                os.environ.pop("CAMPUS_PU_ACCOUNTS_DIR", None)


class TestAConnectionStaysWithTheStudent(unittest.TestCase):
    def test_a_connection_survives_the_service_being_restarted(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            store = make_store(directory)
            try:
                user = store.create_user(
                    name="A", email="a@example.com", password="correct horse 1"
                )
                store.connect(user, "google", secret="the cookies", account="a@x")
                store.connect(user, "whatsapp", secret="the token", extra={"n": "1"})
            finally:
                store.close()

            # The service starts again over the same place.
            again = make_store(directory)
            try:
                user = again.get_user_by_email("a@example.com")
                self.assertIsNotNone(user)
                google = again.connector_for(user, "google")
                self.assertIsNotNone(google)
                self.assertEqual(google["secret"], "the cookies")
                self.assertEqual(google["account"], "a@x")
                whatsapp = again.connector_for(user, "whatsapp")
                self.assertEqual(whatsapp["secret"], "the token")
                self.assertEqual(whatsapp["extra"], {"n": "1"})
            finally:
                again.close()

    def test_a_connection_belongs_to_the_student_who_made_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            store = make_store(directory)
            try:
                first = store.create_user(
                    name="A", email="a@example.com", password="correct horse 1"
                )
                second = store.create_user(
                    name="B", email="b@example.com", password="correct horse 1"
                )
                store.connect(first, "google", secret="a's cookies")
                store.connect(second, "google", secret="b's cookies")
                self.assertEqual(
                    store.connector_for(first, "google")["secret"], "a's cookies"
                )
                self.assertEqual(
                    store.connector_for(second, "google")["secret"], "b's cookies"
                )
            finally:
                store.close()

    def test_a_new_student_has_no_connections(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            store = make_store(directory)
            try:
                store.create_user(
                    name="A", email="a@example.com", password="correct horse 1"
                )
                other = store.create_user(
                    name="B", email="b@example.com", password="correct horse 1"
                )
                self.assertIsNone(store.connector_for(other, "google"))
            finally:
                store.close()


class TestAnOlderCopyIsBroughtIntoTheSharedPlace(unittest.TestCase):
    """The copy the student connected Google in is not left behind."""

    def test_the_connections_come_across(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            old = root / "old copy" / "data"
            old.mkdir(parents=True)
            legacy = make_store(old)
            try:
                user = legacy.create_user(
                    name="A", email="a@example.com", password="correct horse 1"
                )
                legacy.connect(user, "google", secret="the cookies", account="a@x")
                legacy.connect(user, "sims", secret="the password")
                legacy.set_record(user, "sims", {"facts": []})
                legacy.save_conversation(
                    user, "one", title="A chat", turns=[{"role": "user"}]
                )
            finally:
                legacy.close()

            shared = root / "shared"
            shared.mkdir()
            store = make_store(shared)
            try:
                moved = migrate_accounts(
                    store, old / "accounts.db", old / "master.key"
                )
                self.assertEqual(moved["users"], 1)
                self.assertEqual(moved["connectors"], 2)

                user = store.get_user_by_email("a@example.com")
                self.assertIsNotNone(user)
                google = store.connector_for(user, "google")
                self.assertEqual(google["secret"], "the cookies")
                self.assertEqual(google["account"], "a@x")
                self.assertEqual(store.connector_for(user, "sims")["secret"], "the password")
                self.assertEqual(
                    [record["key"] for record in store.list_records(user)], ["sims"]
                )
                self.assertEqual(len(store.list_conversations(user)), 1)
            finally:
                store.close()

    def test_the_newest_connection_wins(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            old = root / "old" / "data"
            old.mkdir(parents=True)
            legacy = make_store(old)
            try:
                user = legacy.create_user(
                    name="A", email="a@example.com", password="correct horse 1"
                )
                legacy.connect(user, "google", secret="the older cookies")
            finally:
                legacy.close()

            shared = root / "shared"
            shared.mkdir()
            store = make_store(shared)
            try:
                user = store.create_user(
                    name="A", email="a@example.com", password="correct horse 1"
                )
                store.connect(user, "google", secret="the newer cookies")
                migrate_accounts(store, old / "accounts.db", old / "master.key")
                self.assertEqual(
                    store.connector_for(user, "google")["secret"], "the newer cookies"
                )
            finally:
                store.close()

    def test_the_old_file_is_never_taken_away(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            old = root / "old" / "data"
            old.mkdir(parents=True)
            legacy = make_store(old)
            try:
                user = legacy.create_user(
                    name="A", email="a@example.com", password="correct horse 1"
                )
                legacy.connect(user, "google", secret="the cookies")
            finally:
                legacy.close()

            shared = root / "shared"
            shared.mkdir()
            store = make_store(shared)
            try:
                migrate_accounts(store, old / "accounts.db", old / "master.key")
                self.assertTrue((old / "accounts.db").exists())
            finally:
                store.close()

    def test_the_gemini_key_comes_across_too(self):
        """A key pasted once should not be pasted again for every copy."""

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            old = root / "old" / "data"
            old.mkdir(parents=True)
            old_settings = Settings.from_env(
                accounts_db=old / "accounts.db",
                accounts_key=old / "master.key",
            )
            save_key(old_settings, "AQ.the-key")

            shared = root / "shared"
            shared.mkdir()
            new_settings = Settings.from_env(
                accounts_db=shared / "accounts.db",
                accounts_key=shared / "master.key",
            )
            self.assertEqual(saved_key(new_settings), "")
            moved = migrate_saved_key(
                new_settings, old / "llm.json", old / "master.key"
            )
            self.assertTrue(moved)
            self.assertEqual(saved_key(new_settings), "AQ.the-key")
            self.assertTrue((old / "llm.json").exists())

    def test_nothing_is_moved_from_nowhere(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            shared = root / "shared"
            shared.mkdir()
            store = make_store(shared)
            try:
                moved = migrate_accounts(
                    store, root / "nowhere" / "accounts.db", root / "nowhere" / "master.key"
                )
                self.assertEqual(moved["users"], 0)
                self.assertEqual(moved["connectors"], 0)
            finally:
                store.close()

    def test_the_file_is_read_only_json_and_the_key_is_never_shown(self):
        """The migrated key is still a secret in the new place."""

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            shared = root / "shared"
            shared.mkdir()
            settings = Settings.from_env(
                accounts_db=shared / "accounts.db",
                accounts_key=shared / "master.key",
            )
            save_key(settings, "AQ.the-key")
            payload = json.loads((shared / "llm.json").read_text(encoding="utf-8"))
            self.assertNotIn("AQ.the-key", json.dumps(payload))


if __name__ == "__main__":
    unittest.main()
