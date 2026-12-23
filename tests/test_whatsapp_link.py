"""Linking a phone by QR code.

A student whose WhatsApp groups hold the answer wants their own groups
read.  Meta's Cloud API cannot do it -- it is for businesses and cannot
see a personal account -- so the phone is linked the way WhatsApp Web
does it: a QR code the phone scans.

The tests here cover the parts that do not need a phone and do not need
the network:

1. **The code is a secret and it is kept encrypted.**  The QR *is* the
   student's WhatsApp identity on this machine; the token the bridge
   answers to is the only thing keeping a stranger on the loopback
   interface out of it.
2. **The session goes away when the phone is unlinked.**  Stopping is
   not forgetting.
3. **The messages are read once.**  The bridge writes them to a file
   and the answering path reads what is new in it.
4. **The interface cannot do it without an account.**  The code is only
   shown to the signed-in student.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from campus_pu import secrets as secret_box
from campus_pu.integrations import whatsapp_link as link_api


class TestTheToken(unittest.TestCase):
    """The token the bridge answers to."""

    def setUp(self):
        self._tmp = TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.settings = _settings(self.root)
        self.link = link_api.WhatsAppLink(self.settings)

    def tearDown(self):
        self._tmp.cleanup()

    def test_the_token_is_the_same_every_time(self):
        """The bridge is started and stopped, and it has to keep the
        same token between them."""

        first = self.link.token()
        second = self.link.token()
        self.assertEqual(first, second)
        self.assertTrue(first)

    def test_the_token_is_not_written_in_the_clear(self):
        self.link.token()
        stored = self.link.token_file.read_text(encoding="utf-8")
        master = secret_box.load_or_create_master_key(
            self.root / "data" / "master.key"
        )
        self.assertNotEqual(stored, self.link.token())
        self.assertEqual(secret_box.decrypt(stored, master), self.link.token())


class TestTheMessages(unittest.TestCase):
    """The messages the bridge receives."""

    def setUp(self):
        self._tmp = TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.link = link_api.WhatsAppLink(_settings(self.root))
        self.link.root.mkdir(parents=True, exist_ok=True)

    def tearDown(self):
        self._tmp.cleanup()

    def _write(self, count: int) -> None:
        with self.link.message_file.open("a", encoding="utf-8") as handle:
            for index in range(count):
                handle.write(
                    json.dumps(
                        {
                            "from": "Nazrul",
                            "group": "CSE 26",
                            "text": f"message {index}",
                            "timestamp": "2026-11-25T12:00:00",
                        }
                    )
                    + "\n"
                )

    def test_nothing_is_read_when_nothing_arrived(self):
        self.assertEqual(self.link.new_messages(), [])

    def test_the_messages_are_read(self):
        self._write(3)
        messages = self.link.new_messages()
        self.assertEqual(len(messages), 3)
        self.assertEqual(messages[0]["from"], "Nazrul")
        self.assertEqual(messages[0]["group"], "CSE 26")

    def test_a_message_is_read_only_once(self):
        self._write(2)
        self.assertEqual(len(self.link.new_messages()), 2)
        self.assertEqual(self.link.new_messages(), [])
        self._write(1)
        self.assertEqual(len(self.link.new_messages()), 1)

    def test_the_groups_are_named(self):
        self._write(2)
        _, groups = self.link._messages()
        self.assertEqual(groups, ["CSE 26"])


class TestTheGroupsThePhoneIsIn(unittest.TestCase):
    """The groups are known from the phone, not only from the messages.

    A group the student is in and that has not said anything never
    appears in a message -- and "which groups am I in?" has to answer
    for it too.
    """

    def setUp(self):
        self._tmp = TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.link = link_api.WhatsAppLink(_settings(self.root))
        self.link.root.mkdir(parents=True, exist_ok=True)

    def tearDown(self):
        self._tmp.cleanup()

    def _write_groups(self, groups):
        with self.link.group_file.open("a", encoding="utf-8") as handle:
            for group in groups:
                handle.write(json.dumps(group) + "\n")

    def test_the_groups_are_read(self):
        self._write_groups(
            [
                {"id": "1@g.us", "name": "CSE Weekend", "participants": 30},
                {"id": "2@g.us", "name": "Quiz Society", "participants": 12},
            ]
        )
        groups = self.link._groups()
        self.assertEqual(len(groups), 2)
        self.assertEqual(groups[0]["name"], "CSE Weekend")

    def test_a_phone_that_has_not_been_linked_has_no_groups(self):
        self.assertEqual(self.link._groups(), [])

    def test_the_status_carries_the_groups(self):
        self._write_groups([{"id": "1@g.us", "name": "CSE Weekend"}])
        status = self.link.status()
        self.assertEqual(status.group_list[0]["name"], "CSE Weekend")


class TestPullingTheHistoryAgain(unittest.TestCase):
    """The whole history is asked for by pairing the phone again.

    WhatsApp pushes the conversations of a phone to a device that is
    **newly paired** -- the request travels with the registration of the
    device, not with an ordinary connection.  So pulling the history
    again means pairing again: the session is forgotten and a fresh code
    is shown.
    """

    def setUp(self):
        self._tmp = TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.link = link_api.WhatsAppLink(_settings(self.root))
        self.link.root.mkdir(parents=True, exist_ok=True)
        self.link.session_dir.mkdir(parents=True, exist_ok=True)
        (self.link.session_dir / "creds.json").write_text("{}", encoding="utf-8")

    def tearDown(self):
        self._tmp.cleanup()

    def test_the_session_is_forgotten_so_that_the_next_pairing_is_new(self):
        started = {}

        def fake_start():
            started["yes"] = True
            return link_api.LinkStatus(state="waiting")

        self.link.start = fake_start  # type: ignore[method-assign]
        status = self.link.pull_history()

        self.assertFalse(self.link.session_dir.exists())
        self.assertTrue(started.get("yes"))
        self.assertIn("Scan the code again", status.note)

    def test_the_messages_that_were_read_are_kept(self):
        """Asking again does not throw away what is already there."""

        with self.link.message_file.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps({"id": "abc", "text": "hello"}) + "\n")

        self.link.start = lambda: link_api.LinkStatus(state="waiting")  # type: ignore[method-assign]
        self.link.pull_history()

        self.assertTrue(self.link.message_file.exists())
        self.assertEqual(len(self.link.new_messages()), 1)


class TestUnlinking(unittest.TestCase):
    """Unlinking forgets; it does not merely stop."""

    def setUp(self):
        self._tmp = TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.link = link_api.WhatsAppLink(_settings(self.root))
        self.link.root.mkdir(parents=True, exist_ok=True)
        self.link.session_dir.mkdir(parents=True, exist_ok=True)
        (self.link.session_dir / "creds.json").write_text("{}", encoding="utf-8")
        self.link.token()

    def tearDown(self):
        self._tmp.cleanup()

    def test_the_session_is_gone_after_unlinking(self):
        self.link.unlink()
        self.assertFalse(self.link.session_dir.exists())
        self.assertFalse(self.link.token_file.exists())

    def test_a_new_token_is_made_after_unlinking(self):
        first = self.link.token()
        self.link.unlink()
        self.assertNotEqual(self.link.token(), first)


class TestTheInterface(unittest.TestCase):
    """The code is only shown to the signed-in student."""

    def setUp(self):
        from campus_pu.api.app import create_app
        from fastapi.testclient import TestClient

        self._tmp = TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.client = TestClient(create_app(_settings(self.root)), base_url="http://localhost")

    def tearDown(self):
        self._tmp.cleanup()

    def test_the_status_needs_an_account(self):
        response = self.client.get("/api/whatsapp/link")
        self.assertEqual(response.status_code, 401)

    def test_linking_needs_an_account(self):
        response = self.client.post("/api/whatsapp/link")
        self.assertEqual(response.status_code, 401)

    def test_unlinking_needs_an_account(self):
        response = self.client.delete("/api/whatsapp/link")
        self.assertEqual(response.status_code, 401)


class TestWaitingForTheCode(unittest.TestCase):
    """The wait for a code, which is what the student's button does.

    A bridge that is *trying again* is on its way to a code: it clears
    the session WhatsApp refused and starts the pairing again.  So the
    wait covers that state, and a student who pressed "Show the code"
    gets the code rather than the words "the link is being made again".
    """

    def setUp(self):
        self._tmp = TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.link = link_api.WhatsAppLink(_settings(self.root))

    def tearDown(self):
        self._tmp.cleanup()

    def _stub(self, states):
        """Make the link report a series of states, in order.

        The last one repeats, so a test does not have to know how many
        times the wait asks.  Each state is a ``(state, qr)`` pair.
        """
        remaining = list(states)

        def status():
            if len(remaining) > 1:
                state, qr = remaining.pop(0)
            elif remaining:
                state, qr = remaining[0]
            else:
                state, qr = "not-started", ""
            return link_api.LinkStatus(state=state, qr=qr)

        self.link.status = status
        return status

    def test_a_code_that_arrives_late_is_still_waited_for(self):
        self._stub(
            [
                ("starting", ""),
                ("reconnecting", ""),
                ("waiting", "data:image/png;base64,AAAA"),
            ]
        )
        status = self.link._wait_for_code(timeout=5.0)
        self.assertEqual(status.state, "waiting")
        self.assertTrue(status.qr)

    def test_a_bridge_that_fails_is_reported_at_once(self):
        self._stub([("error", "")])
        status = self.link._wait_for_code(timeout=5.0)
        self.assertEqual(status.state, "error")

    def test_a_bridge_that_never_comes_up_does_not_hang_for_ever(self):
        self._stub([("not-started", "")])
        status = self.link._wait_for_code(timeout=6.0)
        self.assertEqual(status.state, "not-started")


class TestTheBridgeItself(unittest.TestCase):
    """The part of the bridge that is plain logic, checked for real.

    The disconnect handling was wrong once and the wrongness was
    invisible: Baileys hands the reason over as an *object*, so the
    comparison with "the phone unlinked this device" was never true, a
    dead session was never cleared, and the bridge sat saying
    "reconnecting" for ever while the student waited for a code that
    could not come.  The fix lives in JavaScript, so the test does too --
    and it is run from here so that it is part of the suite rather than
    a script somebody remembers to run.
    """

    def test_the_bridge_understands_a_disconnect(self):
        node = shutil.which("node")
        if node is None:
            self.skipTest("node is not on this machine")
        script = Path(__file__).with_name("bridge_link_state.test.mjs")
        if not script.exists():
            self.skipTest("the bridge test was not installed")
        result = subprocess.run(
            [node, str(script)],
            cwd=str(Path(__file__).resolve().parent.parent),
            capture_output=True,
            text=True,
            timeout=60,
        )
        self.assertEqual(
            result.returncode,
            0,
            "the bridge's own checks failed:\n" + result.stdout + result.stderr,
        )

    def test_the_bridge_reads_the_history_of_the_phone(self):
        """The time of a message and the groups it belongs to.

        A message out of the phone's history was filed with the time it
        was received, so a message of last week looked like one that had
        just arrived, and the groups were only known from the messages --
        so a group the student is in and that has not said anything was
        not known at all.
        """

        node = shutil.which("node")
        if node is None:
            self.skipTest("node is not on this machine")
        script = Path(__file__).with_name("bridge_history.test.mjs")
        if not script.exists():
            self.skipTest("the bridge test was not installed")
        result = subprocess.run(
            [node, str(script)],
            cwd=str(Path(__file__).resolve().parent.parent),
            capture_output=True,
            text=True,
            timeout=60,
        )
        self.assertEqual(
            result.returncode,
            0,
            "the bridge's own checks failed:\n" + result.stdout + result.stderr,
        )


class TestABridgeThatDied(unittest.TestCase):
    """A bridge that has stopped must not say that the phone is linked.

    The bridge died once, in the second after the phone was paired: a
    function of the bridge's own module asked the socket for the names
    of the groups and the socket was not there to ask -- it belonged to
    another function -- and the unhandled rejection ended the process.
    The interface went on saying "your phone is linked" because the
    status file on disk still said so, and a student saw a scan that
    worked and a phone that was never read again.
    """

    def setUp(self):
        self._tmp = TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.link = link_api.WhatsAppLink(_settings(self.root))
        self.link.root.mkdir(parents=True, exist_ok=True)

    def tearDown(self):
        self._tmp.cleanup()

    def test_a_dead_bridge_is_not_a_linked_phone(self):
        # The bridge is installed but not answering: that is the case
        # the status file has to be honest about.  (A machine where the
        # bridge is not installed at all says "not-installed", which is
        # a different thing and a true one.)
        original = link_api.WhatsAppLink.installed
        type(self.link).installed = property(lambda self: True)
        try:
            self.link.status_file.write_text(
                json.dumps({"status": "connected", "phone": "8801@s.whatsapp.net"}),
                encoding="utf-8",
            )
            status = self.link.status()
            self.assertFalse(status.linked)
            self.assertEqual(status.state, "stopped")
            self.assertIn("not being read", status.note)
        finally:
            type(self.link).installed = original

    def test_the_bridge_asks_for_the_groups_with_the_socket_it_has(self):
        """The crash itself: the socket has to be handed to the function."""

        source = (
            Path(link_api.__file__).parent.parent / "whatsapp_bridge" / "bridge.js"
        )
        text = source.read_text(encoding="utf-8")
        self.assertIn("fetchGroups(sock)", text)
        # And a failure that is not handled must not end the bridge.
        self.assertIn("unhandledRejection", text)


def _settings(root: Path):
    from campus_pu.config import Settings

    settings = Settings.from_env(root=root)
    settings.accounts_db = root / "data" / "accounts.db"
    settings.accounts_key = root / "data" / "master.key"
    return settings


if __name__ == "__main__":
    unittest.main()
