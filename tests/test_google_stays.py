"""The Google connection stays, until the student presses Disconnect.

A student connected Google once and then found the assistant saying
"Google Classroom is not connected for this account" while the panel
said CONNECTED.  Three things caused it:

* the reader clicked the **wrapper** on Google's account chooser rather
  than the account tile itself, so the silent sign-in never got past the
  chooser and the student was told to press "Sign in again";
* a renewal that had happened was thrown away when the reading that
  asked for it failed;
* the panel and the answer asked **different questions** about the same
  connection, so they gave different answers.

These are the checks that the three are fixed, and that the connection is
never taken apart by the machine -- only by the student, with the
Disconnect button.
"""

from __future__ import annotations

import json
import re
import tempfile
import unittest
from pathlib import Path

from campus_pu.accounts import AccountStore
from campus_pu.api import accounts as api_accounts
from campus_pu.integrations import google_pages
from campus_pu.personal import PersonalResolver

ROOT = Path(__file__).resolve().parent.parent

EMAIL = "241000001@student.presidency.edu.bd"


def _blob(**extra) -> str:
    """The encrypted blob the Google connector keeps."""
    payload = {
        "email": EMAIL,
        "cookies": [{"name": "SID", "value": "x", "domain": ".google.com"}],
        "created_at": 1.0,
        "signed_in": True,
        "password": "kept",
    }
    payload.update(extra)
    return json.dumps(payload)


def _store() -> tuple[AccountStore, object]:
    folder = Path(tempfile.mkdtemp())
    store = AccountStore(folder / "accounts.db", master_key=folder / "master.key")
    user = store.create_user(name="Soron", email=EMAIL, password="student-password")
    return store, user


def _resolver(store: AccountStore, user) -> PersonalResolver:
    return PersonalResolver(account_store=store, user=user)


class TestTheAccountChooser(unittest.TestCase):
    """The tile is clicked, and not the wrapper around it."""

    def test_the_picker_looks_for_the_element_that_can_be_clicked(self):
        picker = google_pages._PICK_ACCOUNT_JS
        # The button is what Google makes clickable.  The list item
        # around it is a wrapper with no handler on it, and clicking it
        # is clicking nothing.
        self.assertIn("button, [role=\"button\"]", picker)
        self.assertIn("closest(", picker)

    def test_the_picker_asks_for_the_address_in_the_way_google_holds_it(self):
        picker = google_pages._PICK_ACCOUNT_JS
        self.assertIn("data-identifier", picker)
        self.assertIn("data-email", picker)

    def test_the_picker_compares_the_address_in_lower_case(self):
        # Google writes the address as it likes it, and the one the
        # store holds is not always written the same way.
        self.assertIn("toLowerCase()", google_pages._PICK_ACCOUNT_JS)


class TestTheRenewalIsKept(unittest.TestCase):
    """A renewal is kept whether the reading worked or not."""

    def setUp(self):
        self.source = (ROOT / "campus_pu" / "personal.py").read_bytes().decode("utf-8")

    def _block_after(self, marker: str) -> str:
        """The text of the block that follows a marker."""
        start = self.source.index(marker)
        return self.source[start : start + 600]

    def test_the_classroom_keeps_the_session_after_a_failed_reading(self):
        # Google's journey hands out new cookies on the way, and the
        # cookies it hands out are the session that is alive.  A reading
        # that failed must not throw them away.  The marker is the
        # comment in that block, because the same sentence is also used
        # on the OAuth road, where there is no session to keep.
        block = self._block_after("The browser may have signed in again")
        # The session is kept for the Google account it belongs to, so
        # the call carries the name of that account and not only the
        # session.
        self.assertIn("_keep_google_session(session, slot)", block)

    def test_the_calendar_keeps_the_session_after_a_failed_reading(self):
        block = self._block_after("As with the classroom: a renewal")
        self.assertIn("_keep_google_session(session)", block)


class TestOneQuestionOneAnswer(unittest.TestCase):
    """The panel and the answer ask the same question."""

    def setUp(self):
        self.store, self.user = _store()
        self.addCleanup(self.store.close)

    def test_a_session_with_cookies_is_a_session(self):
        self.store.connect(self.user, "google", secret=_blob(), account=EMAIL)
        resolver = _resolver(self.store, self.user)
        self.assertEqual(resolver._google_state(), "session")
        self.assertTrue(resolver._google_connected())

    def test_a_token_is_a_token(self):
        self.store.connect(
            self.user,
            "google",
            secret="",
            account=EMAIL,
            extra={"tokens": {"access_token": "ya29.abc"}},
        )
        resolver = _resolver(self.store, self.user)
        self.assertEqual(resolver._google_state(), "oauth")

    def test_a_connector_without_a_session_is_linked_but_not_signed_in(self):
        # The record is there, but the session it keeps is empty.  This
        # is the state the panel called "connected" while the answer
        # called "not connected".
        self.store.connect(self.user, "google", secret="", account=EMAIL)
        resolver = _resolver(self.store, self.user)
        self.assertEqual(resolver._google_state(), "linked")
        self.assertFalse(resolver._google_connected())

    def test_nothing_connected_is_none(self):
        resolver = _resolver(self.store, self.user)
        self.assertEqual(resolver._google_state(), "none")

    def test_the_panel_says_the_same_thing(self):
        data = {"secret": _blob(), "extra": {}, "account": EMAIL}
        self.assertEqual(api_accounts._google_state(data), "session")
        self.assertEqual(
            api_accounts._google_state(
                {"secret": "", "extra": {"tokens": {"access_token": "a"}}, "account": EMAIL}
            ),
            "oauth",
        )
        self.assertEqual(
            api_accounts._google_state({"secret": "", "extra": {}, "account": EMAIL}),
            "linked",
        )
        self.assertEqual(api_accounts._google_state({}), "none")


class TestTheAnswerTellsTheTruth(unittest.TestCase):
    """The student is told which of the three problems it is."""

    def setUp(self):
        self.source = (ROOT / "campus_pu" / "personal.py").read_bytes().decode("utf-8")

    def test_a_linked_but_empty_session_is_not_called_not_connected(self):
        # The wording is broken over two lines in the source, so the
        # phrase that matters is looked for on its own.
        self.assertIn("session it keeps has to be made again", self.source)
        self.assertIn('state == "linked"', self.source)

    def test_both_the_classroom_and_the_calendar_use_the_state(self):
        self.assertGreaterEqual(
            self.source.count("self._google_state()"), 2, "both use it"
        )


class TestThePanelShowsTheAnsweringPathsReading(unittest.TestCase):
    """The panel and the answer must not make readings of their own.

    A password session cannot renew itself over plain HTTP, so a plain
    reading of one fails as soon as the session has gone old -- and the
    panel used to make exactly that reading, and so told the student to
    sign in again while the answer worked.
    """

    def setUp(self):
        self.source = (ROOT / "campus_pu" / "api" / "accounts.py").read_bytes().decode("utf-8")

    def test_the_summary_does_not_read_google_over_plain_http(self):
        self.assertNotIn("google_session_api.classroom_courses(session)", self.source)
        self.assertNotIn("google_session_api.calendar_events(session)", self.source)

    def test_the_summary_shows_the_record_the_answering_path_keeps(self):
        self.assertIn('get_record(user, "classroom")', self.source)
        self.assertIn('get_record(user, "calendar")', self.source)

    def test_it_says_so_when_there_is_no_reading_yet(self):
        self.assertIn("Google Classroom is connected but has not been read yet", self.source)


class TestOnlyTheStudentCanTakeItApart(unittest.TestCase):
    """The machine never drops the connection by itself."""

    def test_only_the_disconnect_route_removes_a_connector(self):
        source = (ROOT / "campus_pu" / "api" / "accounts.py").read_bytes().decode("utf-8")
        # The only place the store is told to forget a connector is the
        # route the student's Disconnect button calls.
        #
        # There is more than one removal in that route now: a Google
        # account is one of several, so one of them can be taken away
        # without the others going, and without an address the whole
        # connector goes.  Every removal is still **in that route and
        # nowhere else**, which is what this test is for.
        removals = re.findall(r"store\.disconnect\([^)]*\)", source)
        self.assertTrue(removals)
        route = re.search(
            r'@router\.delete\("/me/connectors/\{name\}".*?(?=\n    @router\.)',
            source,
            re.S,
        )
        self.assertIsNotNone(route)
        self.assertEqual(
            route.group(0).count("store.disconnect("), len(removals), removals
        )

    def test_the_reading_never_disconnects(self):
        source = (ROOT / "campus_pu" / "personal.py").read_bytes().decode("utf-8")
        self.assertNotIn(".disconnect(", source)

    def test_the_refresher_never_disconnects(self):
        source = (ROOT / "campus_pu" / "refresh.py").read_bytes().decode("utf-8")
        self.assertNotIn(".disconnect(", source)


class TestThePanelSaysWhatIsTrue(unittest.TestCase):
    """The card says the same thing the answer says."""

    def setUp(self):
        self.js = (ROOT / "campus_pu" / "api" / "web" / "app.js").read_bytes().decode("utf-8")

    def test_the_card_says_the_session_renews_itself(self):
        self.assertIn("and the session renews itself", self.js)

    def test_the_card_does_not_say_it_is_waiting_for_a_sign_in_that_happened(self):
        # The card used to say "waiting for Google's sign-in" on the
        # strength of a field the server never sent, so a student who
        # was signed in was told they were waiting.
        self.assertNotIn("waiting for Google's sign-in", self.js)


if __name__ == "__main__":
    unittest.main()
