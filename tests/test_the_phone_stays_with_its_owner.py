"""The phone belongs to an account, and it stays connected.

The student asked for three things about the phone: that it work, that
it stay connected **with the user id**, and that it fetch live data
constantly.  Each of them was broken, and each has a rule now:

* the phone's home is **with the accounts**, so a link belongs to the
  account that made it and follows that account from one copy of
  CAMPUS.PU to the next;
* the phone is **recorded against an account**, and its messages are
  read for that account and for no other -- a phone is somebody's own,
  and the messages in it are theirs;
* the bridge **comes back by itself** when it is found dead, because the
  session is on disk and nobody has to scan a code again;
* the phone is **read on its own clock**, because a message in a group
  chat is a question being asked now.

These are the tests that say so.
"""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from campus_pu.accounts import AccountStore
from campus_pu.config import Settings
from campus_pu.integrations import whatsapp_link as link_api
from campus_pu.refresh import PhoneWatcher, Refresher


def make_store() -> AccountStore:
    folder = Path(tempfile.mkdtemp())
    return AccountStore(
        folder / "accounts.db", master_key=folder / "master.key"
    )


def make_user(store: AccountStore, email: str = "s@pu.edu.bd"):
    return store.create_user(
        name="Soron", email=email, password="hunter2hunter2"
    )


def settings_for(root: Path) -> Settings:
    settings = Settings.from_env(root=root)
    settings.accounts_db = root / "data" / "accounts.db"
    settings.accounts_key = root / "data" / "master.key"
    settings.phone_dir = root / "data" / "phone"
    return settings


# ----------------------------------------------------------------------
# the phone lives with the accounts
# ----------------------------------------------------------------------


class TestThePhoneLivesWithTheAccounts(unittest.TestCase):
    """A link belongs to the account, not to a copy of the project."""

    def test_the_phone_is_kept_beside_the_accounts(self):
        """The phone's home is the accounts' home.

        The student has a lot of copies of CAMPUS.PU and had to connect
        their phone again in every one of them.  The accounts moved to one
        place on the machine; the phone moves with them.
        """

        root = Path(tempfile.mkdtemp())
        settings = settings_for(root)
        link = link_api.WhatsAppLink(settings)
        self.assertEqual(link.root, settings.accounts_db.parent / "phone")

    def test_a_copy_told_where_it_lives_keeps_its_own_phone(self):
        """A separate installation is a separate installation."""

        root = Path(tempfile.mkdtemp())
        settings = Settings.from_env(root=root)
        self.assertEqual(settings.phone_dir, root / "data" / "phone")

    def test_the_session_that_was_in_the_old_place_is_moved(self):
        """A student who already linked their phone keeps it.

        The phone moved in with the accounts.  What was in the old place
        is moved -- not copied, and not thrown away -- so that nobody has
        to scan the code again because the project learned a better
        place to keep it.
        """

        root = Path(tempfile.mkdtemp())
        settings = settings_for(root)
        old = root / "whatsapp"
        (old / "session").mkdir(parents=True)
        (old / "session" / "creds.json").write_text("{}", encoding="utf-8")

        link = link_api.WhatsAppLink(settings)
        link.move_the_phone()

        self.assertTrue((link.session_dir / "creds.json").exists())
        self.assertFalse((old / "session").exists())


# ----------------------------------------------------------------------
# the phone belongs to an account
# ----------------------------------------------------------------------


class TestThePhoneBelongsToAnAccount(unittest.TestCase):
    """The phone is recorded against the account that scanned the code."""

    def setUp(self):
        self.store = make_store()
        self.user = make_user(self.store)

    def test_the_account_that_linked_the_phone_owns_it(self):
        self.store.link_phone(self.user, account="+8801700000000")
        owner = self.store.phone_owner()
        self.assertIsNotNone(owner)
        self.assertEqual(owner.id, self.user.id)

    def test_an_account_with_no_phone_owns_none(self):
        self.assertIsNone(self.store.phone_owner())

    def test_unlinking_gives_the_phone_back(self):
        self.store.link_phone(self.user)
        self.store.unlink_phone(self.user)
        self.assertIsNone(self.store.phone_owner())

    def test_a_phone_with_no_owner_is_taken_by_the_last_account_to_sign_in(self):
        """A phone that was linked before the record existed still belongs to somebody.

        The session is on disk and nobody has claimed it, so an unowned
        phone is a phone that nobody reads.  The account that signed in
        last takes it -- one machine, one phone, one account -- so a
        student who has already linked their phone does not have to link
        it again.
        """

        from campus_pu.api.accounts import Accounts

        root = Path(tempfile.mkdtemp())
        settings = settings_for(root)
        # A phone that was linked before: a session on disk, and nobody
        # holding the record of it.
        (settings.phone_dir / "session").mkdir(parents=True)
        (settings.phone_dir / "session" / "creds.json").write_text("{}", encoding="utf-8")

        store = AccountStore(settings.accounts_db, master_key=settings.accounts_key)
        first = store.create_user(name="One", email="one@pu.edu.bd", password="hunter2hunter2")
        second = store.create_user(name="Two", email="two@pu.edu.bd", password="hunter2hunter2")
        store.authenticate(first.email, "hunter2hunter2")
        store.authenticate(second.email, "hunter2hunter2")

        service = Accounts(settings, {})
        service.adopt_the_phone()

        owner = store.phone_owner()
        self.assertIsNotNone(owner)
        self.assertEqual(owner.id, second.id)

    def test_a_phone_that_is_already_owned_is_not_taken_away(self):
        from campus_pu.api.accounts import Accounts

        root = Path(tempfile.mkdtemp())
        settings = settings_for(root)
        (settings.phone_dir / "session").mkdir(parents=True)
        (settings.phone_dir / "session" / "creds.json").write_text("{}", encoding="utf-8")

        store = AccountStore(settings.accounts_db, master_key=settings.accounts_key)
        first = store.create_user(name="One", email="one@pu.edu.bd", password="hunter2hunter2")
        second = store.create_user(name="two", email="two@pu.edu.bd", password="hunter2hunter2")
        store.link_phone(first)

        service = Accounts(settings, {})
        service.adopt_the_phone()

        owner = store.phone_owner()
        self.assertIsNotNone(owner)
        self.assertEqual(owner.id, first.id)

    def test_the_messages_are_read_for_the_owner_and_for_nobody_else(self):

        other = make_user(self.store, email="other@pu.edu.bd")
        link = SimpleNamespace(
            new_messages=lambda: [
                {
                    "id": "m1",
                    "from": "Joyanto",
                    "group_id": "g1@g.us",
                    "text": "the lab sheet is here",
                    "timestamp": "2026-12-01T09:12:00",
                    "kind": "live",
                }
            ],
            media_dir=Path(tempfile.mkdtemp()),
        )
        refresher = Refresher(
            store_factory=lambda: self.store,
            resolver_factory=lambda user: None,
            whatsapp_link=link,
        )
        refresher._reindex = lambda: None

        # Nobody owns the phone yet, so nobody is shown its messages.
        self.assertIsNone(refresher._refresh_whatsapp_link(self.user, None))

        self.store.link_phone(self.user)
        payload = refresher._refresh_whatsapp_link(self.user, None)
        self.assertIsNotNone(payload)
        self.assertEqual(len(payload["payload"]["messages"]), 1)

        # The other account is not the owner, so the phone is not read
        # for them.
        self.assertIsNone(refresher._refresh_whatsapp_link(other, None))

    def test_the_panel_is_told_whose_phone_it_is(self):
        """The panel must say whose phone it is, and must not lie about it.

        The phone belongs to this account, and the panel says so.  It is
        not **connected** in this test -- there is no bridge on this
        machine -- and the panel must not say that it is: the card
        beside it would be telling the student a different thing.
        """

        from fastapi.testclient import TestClient

        from campus_pu.api.app import create_app

        root = Path(tempfile.mkdtemp())
        client = TestClient(create_app(settings_for(root)), base_url="http://localhost")
        response = client.post(
            "/signup",
            json={
                "name": "Soron",
                "email": "panel@pu.edu.bd",
                "password": "hunter2hunter2",
            },
        )
        self.assertEqual(response.status_code, 200)
        client.post("/login", json={"email": "panel@pu.edu.bd", "password": "hunter2hunter2"})

        store = AccountStore(
            settings_for(root).accounts_db,
            master_key=settings_for(root).accounts_key,
        )
        user = store.get_user_by_email("panel@pu.edu.bd")
        self.assertIsNotNone(user)
        store.link_phone(user, account="+8801700000000")

        connectors = client.get("/me/connectors").json()["connectors"]
        self.assertIn("phone", connectors)
        self.assertTrue(connectors["phone"]["recorded"])
        self.assertFalse(connectors["phone"]["connected"])
        self.assertEqual(connectors["phone"]["account"], "+8801700000000")


# ----------------------------------------------------------------------
# the bridge comes back by itself
# ----------------------------------------------------------------------


class TestTheBridgeComesBack(unittest.TestCase):
    """A link that is only alive while somebody is watching is not a link."""

    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.link = link_api.WhatsAppLink(settings_for(self.root))

    def test_a_bridge_that_is_not_running_says_so(self):
        self.assertFalse(self.link.running)

    def test_resuming_does_not_wait_for_a_code(self):
        """The phone has been linked before, so there is no code to wait for.

        Waiting for a code that is never coming would hold the service up
        for half a minute every time it starts.
        """

        waited = []

        def fake_wait(timeout: float = 25.0):
            waited.append(timeout)
            return link_api.LinkStatus(state="waiting")

        self.link._wait_for_code = fake_wait  # type: ignore[method-assign]
        self.link.start = lambda **kwargs: link_api.LinkStatus(  # type: ignore[method-assign]
            state="starting"
        )

        self.link.resume()
        self.assertEqual(waited, [])

    def test_the_watcher_starts_the_bridge_again_when_it_is_dead(self):
        """The bridge is a child process, and child processes die."""

        store = make_store()
        user = make_user(store)
        store.link_phone(user)

        started = []

        class _Link:
            running = False

            def resume(self):
                started.append(True)
                return link_api.LinkStatus(state="starting")

        refresher = Refresher(
            store_factory=lambda: store,
            resolver_factory=lambda who: None,
            whatsapp_link=_Link(),
        )
        refresher.refresh_phone = lambda: None  # type: ignore[method-assign]
        watcher = PhoneWatcher(refresher, interval=0.01)

        watcher._pass()
        self.assertEqual(len(started), 1)
        self.assertEqual(watcher.restarts, 1)

    def test_the_watcher_leaves_the_bridge_alone_when_it_is_running(self):
        store = make_store()
        user = make_user(store)
        store.link_phone(user)

        started = []

        class _Link:
            running = True

            def resume(self):
                started.append(True)
                return link_api.LinkStatus(state="starting")

        refresher = Refresher(
            store_factory=lambda: store,
            resolver_factory=lambda who: None,
            whatsapp_link=_Link(),
        )
        refresher.refresh_phone = lambda: None  # type: ignore[method-assign]
        watcher = PhoneWatcher(refresher, interval=0.01)

        watcher._pass()
        self.assertEqual(started, [])

    def test_the_watcher_leaves_the_bridge_alone_when_no_phone_is_linked(self):
        """There is nothing to read, so there is no bridge to keep."""

        store = make_store()
        make_user(store)

        started = []

        class _Link:
            running = False

            def resume(self):
                started.append(True)
                return link_api.LinkStatus(state="starting")

        refresher = Refresher(
            store_factory=lambda: store,
            resolver_factory=lambda who: None,
            whatsapp_link=_Link(),
        )
        refresher.refresh_phone = lambda: None  # type: ignore[method-assign]
        watcher = PhoneWatcher(refresher, interval=0.01)

        watcher._pass()
        self.assertEqual(started, [])


# ----------------------------------------------------------------------
# the phone is read on its own clock
# ----------------------------------------------------------------------


class TestThePhoneIsReadOften(unittest.TestCase):
    """A message in a group chat is a question being asked now."""

    def test_the_phone_has_a_clock_of_its_own(self):
        from campus_pu.config import Settings as S

        settings = S.from_env()
        self.assertLessEqual(settings.phone_poll_seconds, 30)

    def test_the_phone_is_read_on_the_ten_second_clock(self):
        from campus_pu.config import Settings as S

        # The phone used to be read every eight seconds beside a
        # sixty-second record clock, and two clocks for one source are
        # two clocks that can disagree about when a message arrived.
        # The phone now keeps the same promise the rest of the record
        # keeps: ten seconds, and never longer than that.
        settings = S.from_env()
        self.assertLessEqual(settings.phone_poll_seconds, 10)
        self.assertGreater(settings.phone_poll_seconds, 0)


if __name__ == "__main__":
    unittest.main()
