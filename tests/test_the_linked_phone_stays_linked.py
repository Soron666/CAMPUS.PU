"""A linked phone stays linked, whether or not the bridge is running.

The student's complaint: *"my phone says connected but here it doesn't
say linked"*.  WhatsApp says the phone is connected, and the panel says
"not linked" -- two truths about one phone.

The cause: ``linked`` was true only while the bridge process was
running **in this service**.  A phone linked before a service restart,
or after the bridge died, showed "not linked" even though the phone's
session -- its identity on disk -- was still there.  The link belongs to
the phone, not to the bridge: a session on disk is a linked phone, and
the panel says the bridge will read it again the moment it is started.

Run:
    python run_tests.py
"""

from __future__ import annotations

import json
import tempfile
import unittest
from unittest import mock
from pathlib import Path

from campus_pu.config import Settings
from campus_pu.integrations.whatsapp_link import WhatsAppLink


def settings_for(root: Path) -> Settings:
    settings = Settings.from_env(root=root)
    settings.accounts_db = root / "data" / "accounts.db"
    settings.accounts_key = root / "data" / "master.key"
    settings.phone_dir = root / "data" / "phone"
    return settings


class TestALinkedPhoneStaysLinked(unittest.TestCase):
    """The session on disk is the link, not the bridge process."""

    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.settings = settings_for(self.root)
        self.link = WhatsAppLink(self.settings)

    def test_a_session_on_disk_is_a_linked_phone(self):
        # The phone's identity is on disk: the session directory holds
        # the credentials the bridge reconnects with.
        self.link.session_dir.mkdir(parents=True, exist_ok=True)
        (self.link.session_dir / "creds.json").write_text("{}", encoding="utf-8")
        self.assertTrue(self.link.session_exists())

    @mock.patch.object(WhatsAppLink, "installed", new=True)
    def test_the_status_says_linked_when_the_bridge_is_not_running(self):
        # The bridge is not running (no process), but the session is on
        # disk.  The status must say the phone is linked, not "not
        # linked" -- this is the student's complaint.
        self.link.session_dir.mkdir(parents=True, exist_ok=True)
        (self.link.session_dir / "creds.json").write_text("{}", encoding="utf-8")
        status = self.link.status()
        self.assertTrue(status.linked, status.note)
        self.assertIn(status.state, ("connected", "linked", "stopped"))

    @mock.patch.object(WhatsAppLink, "installed", new=True)
    def test_a_stopped_bridge_with_a_session_says_linked(self):
        # The bridge wrote "connected" to the status file and then died.
        # The phone is still linked: the session is on disk.
        self.link.session_dir.mkdir(parents=True, exist_ok=True)
        (self.link.session_dir / "creds.json").write_text("{}", encoding="utf-8")
        self.link.status_file.write_text(
            json.dumps({"status": "connected", "phone": "8801711223344"}),
            encoding="utf-8",
        )
        status = self.link.status()
        self.assertTrue(status.linked, status.note)

    def test_no_session_means_not_linked(self):
        # No session on disk: the phone has never been linked, and the
        # status must not claim it is.
        status = self.link.status()
        self.assertFalse(status.linked)


if __name__ == "__main__":
    unittest.main()
