"""Classroom command answers follow this student's Google connections."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from campus_pu.api.accounts import Accounts
from campus_pu.commands import BY_NAME
from campus_pu.config import Settings


class TestClassroomCommandConnectionTruth(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        settings = Settings.from_env(root=self.root)
        settings.accounts_db = self.root / "accounts.db"
        settings.accounts_key = self.root / "master.key"
        settings.legacy_accounts_db = self.root / "legacy-accounts.db"
        settings.legacy_accounts_key = self.root / "legacy-master.key"
        self.accounts = Accounts(settings, {})
        # Command records do not read WhatsApp live; keep this test away
        # from any optional bridge setup as well.
        self.accounts._whatsapp_link = object()
        self.user = self.accounts.store.create_user(
            name="Test Student", email="student@example.test", password="local-test-password"
        )
        self.addCleanup(self.accounts.close)

    def _connect_two_google_accounts(self):
        self.accounts.store.connect(
            self.user, "google", secret="", account="first@example.test"
        )
        self.accounts.store.connect(
            self.user,
            "google:2",
            secret="",
            account="second@example.test",
            extra={"tokens": {"access_token": "synthetic-test-token"}},
        )
        self.assertEqual(
            self.accounts.store.connector_slots(self.user, "google"),
            ["google", "google:2"],
        )

    def _records(self, fetch_classroom, *, cached=None):
        if cached is not None:
            self.accounts.store.set_record(self.user, "classroom", cached)
        resolver = self.accounts.resolver(self.user)
        resolver._fetch_classroom_record = fetch_classroom
        resolver._fetch_calendar_record = lambda: []
        return resolver.command_records()

    def test_second_connected_google_slot_is_not_reported_as_disconnected(self):
        self._connect_two_google_accounts()
        records = self._records(lambda: None)

        self.assertEqual(records.classroom_status, "empty")
        answer = BY_NAME["classrooms"].run(records).text
        self.assertIn("Google Classroom is connected", answer)
        self.assertIn("returned no course data", answer)
        self.assertNotIn("not connected", answer)
        self.assertNotIn("Connect Google Classroom", answer)

    def test_no_google_connection_is_still_reported_as_not_connected(self):
        records = self._records(lambda: None)

        self.assertEqual(records.classroom_status, "not_connected")
        answer = BY_NAME["classrooms"].run(records).text
        self.assertIn("Google Classroom is not connected", answer)
        self.assertIn("Connect Google Classroom", answer)

    def test_connected_but_failing_classroom_read_is_not_a_disconnect(self):
        self._connect_two_google_accounts()
        resolver = self.accounts.resolver(self.user)

        def failed_read():
            resolver._notes.append("Google Classroom could not be read. synthetic outage")
            return None

        resolver._fetch_classroom_record = failed_read
        resolver._fetch_calendar_record = lambda: []
        records = resolver.command_records()

        self.assertEqual(records.classroom_status, "read_failed")
        answer = BY_NAME["assignments"].run(records).text
        self.assertIn("Google Classroom is connected", answer)
        self.assertIn("latest read failed", answer)
        self.assertIn("synthetic outage", answer)
        self.assertNotIn("not connected", answer)

    def test_failed_refresh_uses_saved_courses_and_marks_them_stale(self):
        self._connect_two_google_accounts()
        cached = {
            "_fetched_at": 1.0,
            "courses": [
                {
                    "id": "course-1",
                    "name": "CSE401",
                    "assignments": [{"title": "Old assignment"}],
                }
            ],
        }
        resolver = self.accounts.resolver(self.user)

        def failed_read():
            resolver._notes.append("Google Classroom could not be read. synthetic outage")
            return None

        resolver._fetch_classroom_record = failed_read
        resolver._fetch_calendar_record = lambda: []
        self.accounts.store.set_record(self.user, "classroom", cached)
        records = resolver.command_records()

        self.assertEqual(records.classroom_status, "stale")
        self.assertEqual(records.courses[0]["name"], "CSE401")
        answer = BY_NAME["classrooms"].run(records).text
        self.assertIn("CSE401", answer)
        self.assertIn("older saved reading", answer)
        self.assertIn("synthetic outage", answer)


if __name__ == "__main__":
    unittest.main()
