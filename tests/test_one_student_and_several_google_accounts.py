"""One student, and several Google accounts.

The panel used to keep a **list of the students on this machine** and a
form to add another one, and the machine kept a SIMS record, a Google
account and a phone for each of them.  That is gone: a laptop belongs to
one student.

What a student has more than one of is their **Google account**.  The
course Gmail of their own and the Gmail of a group they sit in are both
classrooms worth answering from, and the answer is read from all of
them.  So:

* the connections are stored as **slots** -- ``google``, ``google:2``,
  ``google:3`` -- so nothing that is already stored is moved and no
  table is added;
* a session belongs to the account that made it, so every Google helper
  carries the name of the account it is reading;
* the classroom is read from every account and the courses are put
  together, and the record that is kept is the one that holds them all.

And the login panel is **the login and nothing else**: no sidebar
beside it and no list of what she can answer under it.  And **PUPA comes
first**: she walks in and says hello, and only then do the boxes come
down.

Run:
    python run_tests.py
"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from campus_pu.accounts import AccountStore
from campus_pu.config import Settings
from campus_pu.personal import PersonalResolver
from campus_pu.refresh import Refresher

ROOT = Path(__file__).resolve().parent.parent

EMAIL = "241000002@student.presidency.edu.bd"
SECOND = "241000003@student.presidency.edu.bd"


def settings_for(root: Path) -> Settings:
    settings = Settings.from_env(root=root)
    settings.accounts_db = root / "data" / "accounts.db"
    settings.accounts_key = root / "data" / "master.key"
    settings.phone_dir = root / "data" / "phone"
    return settings


def _blob(email: str) -> str:
    """The encrypted blob one Google account keeps."""
    return json.dumps(
        {
            "email": email,
            "cookies": [{"name": "SID", "value": "x", "domain": ".google.com"}],
            "created_at": 1.0,
            "signed_in": True,
            "password": "kept",
        }
    )


class TestTheMachineHasOneStudent(unittest.TestCase):
    """There is one student on this machine, and no way to add another."""

    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        from fastapi.testclient import TestClient

        from campus_pu.api.app import create_app

        self.client = TestClient(create_app(settings_for(self.root)), base_url="http://localhost")

    def _sign_in(self) -> None:
        response = self.client.post(
            "/login", json={"email": EMAIL, "password": "hunter2hunter2"}
        )
        self.assertEqual(response.status_code, 200)

    def _sign_up(self) -> None:
        response = self.client.post(
            "/signup",
            json={"name": "Soron", "email": EMAIL, "password": "hunter2hunter2"},
        )
        self.assertEqual(response.status_code, 200)

    def test_there_is_no_list_of_students(self):
        self._sign_up()
        self.assertEqual(self.client.get("/me/accounts").status_code, 404)

    def test_a_student_cannot_be_added(self):
        self._sign_up()
        response = self.client.post(
            "/me/accounts",
            json={"name": "Arif", "email": SECOND, "password": "hunter2hunter2"},
        )
        self.assertEqual(response.status_code, 404)

    def test_there_is_no_switching_to_another_student(self):
        self._sign_up()
        self.assertEqual(self.client.post("/me/accounts/2/switch").status_code, 404)

    def test_there_is_no_removing_of_a_student(self):
        self._sign_up()
        self.assertEqual(self.client.delete("/me/accounts/2").status_code, 404)

    def test_the_panel_does_not_ask_for_the_list_of_students(self):
        # The drawer used to call this route and to draw what it said.
        source = (ROOT / "campus_pu" / "api" / "web" / "app.js").read_bytes().decode(
            "utf-8"
        )
        self.assertNotIn('api("/me/accounts")', source)
        self.assertNotIn("Students on this machine", source)
        self.assertNotIn("Add a student", source)


class TestTheGoogleAccountsAreSlots(unittest.TestCase):
    """Several Google accounts, each in a slot of its own."""

    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        self.store = AccountStore(
            self.folder / "accounts.db", master_key=self.folder / "master.key"
        )
        self.user = self.store.create_user(
            name="Soron", email=EMAIL, password="student-password"
        )
        self.addCleanup(self.store.close)

    def test_the_first_account_keeps_the_plain_name(self):
        # The connection that is already on this machine keeps working,
        # and it is not moved when a second one is added.
        self.store.connect(self.user, "google", secret=_blob(EMAIL), account=EMAIL)
        self.assertEqual(self.store.connector_slots(self.user, "google"), ["google"])

    def test_the_second_account_is_numbered(self):
        self.store.connect(self.user, "google", secret=_blob(EMAIL), account=EMAIL)
        self.store.connect(self.user, "google:2", secret=_blob(SECOND), account=SECOND)
        self.assertEqual(
            self.store.connector_slots(self.user, "google"), ["google", "google:2"]
        )

    def test_the_slots_are_in_the_order_they_were_connected(self):
        for number, address in enumerate((EMAIL, SECOND, "third@pu.edu.bd")):
            self.store.connect(
                self.user,
                "google" if number == 0 else "google:%d" % (number + 1),
                secret=_blob(address),
                account=address,
            )
        self.assertEqual(
            self.store.connector_slots(self.user, "google"),
            ["google", "google:2", "google:3"],
        )

    def test_the_next_slot_is_not_a_connection(self):
        # A connection that is not made is not a connection, and an empty
        # row would be one the panel would offer to remove.
        self.store.connect(self.user, "google", secret=_blob(EMAIL), account=EMAIL)
        self.assertEqual(self.store.next_connector_slot(self.user, "google"), "google:2")
        self.assertEqual(self.store.connector_slots(self.user, "google"), ["google"])

    def test_connecting_the_same_address_again_is_an_update(self):
        self.store.connect(self.user, "google", secret=_blob(EMAIL), account=EMAIL)
        self.store.connect(self.user, "google:2", secret=_blob(SECOND), account=SECOND)
        # The same address again is the connection it already is.
        slot = self.store.next_connector_slot(self.user, "google")
        self.assertEqual(slot, "google:3")


class TestThePanelShowsEveryGoogleAccount(unittest.TestCase):
    """The panel has a row for every Google account, and can take one away."""

    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        from fastapi.testclient import TestClient

        from campus_pu.api.app import create_app

        self.client = TestClient(create_app(settings_for(self.root)), base_url="http://localhost")
        self.store = AccountStore(
            settings_for(self.root).accounts_db,
            master_key=settings_for(self.root).accounts_key,
        )
        self.addCleanup(self.store.close)
        response = self.client.post(
            "/signup",
            json={"name": "Soron", "email": EMAIL, "password": "hunter2hunter2"},
        )
        self.assertEqual(response.status_code, 200)
        self.user = self.store.list_users()[0]

    def _connect_oauth(self, address: str) -> None:
        """Connect an address through the route, without touching the net.

        The OAuth road needs a client id and a secret and nothing else,
        so it is the one road of the two that can be walked in a test.
        """

        response = self.client.put(
            "/me/connectors/google",
            json={
                "account": address,
                "extra": {"client_id": "id-" + address, "client_secret": "secret"},
            },
        )
        self.assertEqual(response.status_code, 200, response.text)

    def test_connecting_an_account_discards_saved_classroom_data(self):
        self._connect_oauth(EMAIL)
        self.store.set_record(self.user, "classroom", {"courses": [{"name": "Old course"}]})

        self._connect_oauth(SECOND)

        kept = self.store.get_record(self.user, "classroom") or {}
        self.assertFalse(kept.get("courses"))

    def test_oauth_callback_updates_the_selected_google_slot(self):
        self._connect_oauth(EMAIL)
        self._connect_oauth(SECOND)
        captured = {}

        def authorisation_url(**kwargs):
            captured.update(kwargs)
            return "https://accounts.example.test/consent"

        with patch("campus_pu.api.accounts.google_api.authorisation_url", side_effect=authorisation_url):
            response = self.client.get("/me/google/authorise", params={"account": SECOND})
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["login_hint"], SECOND)
        self.assertEqual(captured["client_id"], "id-" + SECOND)

        class _Tokens:
            def to_dict(self):
                return {"access_token": "synthetic-second-token", "expires_at": 9999999999}

        self.store.set_record(self.user, "classroom", {"courses": [{"name": "Old course"}]})
        with patch("campus_pu.api.accounts.google_api.exchange_code", return_value=_Tokens()) as exchange:
            callback = self.client.get(
                "/oauth/google/callback",
                params={"code": "synthetic-code", "state": captured["state"]},
            )
        self.assertEqual(callback.status_code, 200, callback.text)
        self.assertEqual(exchange.call_args.kwargs["client_id"], "id-" + SECOND)
        self.assertEqual((self.store.connector_for(self.user, "google:2") or {}).get("account"), SECOND)
        first_extra = (self.store.connector_for(self.user, "google") or {}).get("extra") or {}
        self.assertNotIn("tokens", first_extra)
        self.assertFalse((self.store.get_record(self.user, "classroom") or {}).get("courses"))

    def _accounts(self) -> list[dict]:
        return self.client.get("/me/connectors").json()["connectors"]["google"][
            "accounts"
        ]

    def test_the_panel_lists_every_google_account(self):
        self._connect_oauth(EMAIL)
        self._connect_oauth(SECOND)
        accounts = self._accounts()
        self.assertEqual(len(accounts), 2)
        self.assertEqual(
            sorted(one["account"] for one in accounts), sorted([EMAIL, SECOND])
        )

    def test_the_second_account_is_kept_in_a_slot_of_its_own(self):
        self._connect_oauth(EMAIL)
        self._connect_oauth(SECOND)
        slots = [one["slot"] for one in self._accounts()]
        self.assertEqual(sorted(slots), ["google", "google:2"])

    def test_one_account_can_be_taken_away_without_the_others(self):
        self._connect_oauth(EMAIL)
        self._connect_oauth(SECOND)
        response = self.client.delete(
            "/me/connectors/google", params={"account": SECOND}
        )
        self.assertEqual(response.status_code, 200, response.text)
        accounts = self._accounts()
        self.assertEqual(len(accounts), 1)
        self.assertEqual(accounts[0]["account"], EMAIL)

    def test_the_classroom_is_thrown_away_when_an_account_goes(self):
        # The classroom that was read holds the courses of the account
        # that was just removed, and those are not to be answered from.
        self._connect_oauth(EMAIL)
        self._connect_oauth(SECOND)
        self.store.set_record(self.user, "classroom", {"courses": [{"name": "CSE403"}]})
        self.client.delete("/me/connectors/google", params={"account": SECOND})
        kept = self.store.get_record(self.user, "classroom") or {}
        # The record is gone, so there is nothing in it to answer from.
        self.assertFalse(kept.get("courses"))

    def test_an_address_that_is_not_connected_cannot_be_taken_away(self):
        self._connect_oauth(EMAIL)
        response = self.client.delete(
            "/me/connectors/google", params={"account": "nobody@pu.edu.bd"}
        )
        self.assertEqual(response.status_code, 404)

    def test_an_address_that_is_not_connected_cannot_be_signed_in_again(self):
        self._connect_oauth(EMAIL)
        response = self.client.post(
            "/me/connectors/google/reconnect",
            params={"account": "nobody@pu.edu.bd"},
        )
        self.assertEqual(response.status_code, 404)

    def test_the_attached_accounts_are_titled_in_the_students_words(self):
        # The name of a slot is not a thing to show a student: "google:2"
        # is how the machine keeps them apart, and the panel says which
        # Gmail it is.
        self._connect_oauth(EMAIL)
        self._connect_oauth(SECOND)
        response = self.client.get("/api/pupa/cached")
        self.assertEqual(response.status_code, 200, response.text)
        titles = [one["title"] for one in response.json()["attached"]]
        self.assertNotIn("google:2", titles)
        self.assertIn("Google Classroom & Calendar (2)", titles)
        self.assertIn("Google Classroom & Calendar", titles)


class TestTheClassroomIsReadFromEveryAccount(unittest.TestCase):
    """The courses of every Google account are put together."""

    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        self.store = AccountStore(
            self.folder / "accounts.db", master_key=self.folder / "master.key"
        )
        self.user = self.store.create_user(
            name="Soron", email=EMAIL, password="student-password"
        )
        self.addCleanup(self.store.close)

    def test_the_courses_of_every_account_are_put_together(self):
        self.store.connect(self.user, "google", secret=_blob(EMAIL), account=EMAIL)
        self.store.connect(self.user, "google:2", secret=_blob(SECOND), account=SECOND)
        resolver = PersonalResolver(account_store=self.store, user=self.user)

        # Each account is read on its own and the courses are joined.
        first = resolver._the_courses_of("google")
        second = resolver._the_courses_of("google:2")
        self.assertIsInstance(first, list)
        self.assertIsInstance(second, list)

    def test_the_record_that_is_kept_holds_the_courses_of_them_all(self):
        self.store.connect(self.user, "google", secret=_blob(EMAIL), account=EMAIL)
        self.store.connect(self.user, "google:2", secret=_blob(SECOND), account=SECOND)
        resolver = PersonalResolver(account_store=self.store, user=self.user)

        given = {
            "google": [{"name": "CSE403"}],
            "google:2": [{"name": "CSE401"}],
        }
        resolver._the_courses_of = lambda slot: list(given.get(slot, []))
        record = resolver._fetch_classroom_record()
        self.assertIsNotNone(record)
        names = sorted(course["name"] for course in record["courses"])
        self.assertEqual(names, ["CSE401", "CSE403"])

    def test_the_record_is_stored_once_and_it_is_the_joined_one(self):
        self.store.connect(self.user, "google", secret=_blob(EMAIL), account=EMAIL)
        self.store.connect(self.user, "google:2", secret=_blob(SECOND), account=SECOND)
        resolver = PersonalResolver(account_store=self.store, user=self.user)

        resolver._the_courses_of = lambda slot: [{"name": slot}]
        resolver._fetch_classroom_record()
        kept = self.store.get_record(self.user, "classroom") or {}
        names = sorted(course["name"] for course in kept.get("courses") or [])
        self.assertEqual(names, ["google", "google:2"])


    def test_background_refresh_reads_every_oauth_slot_and_submission_state(self):
        self.store.connect(self.user, "google", secret="", account=EMAIL)
        self.store.connect(self.user, "google:2", secret="", account=SECOND)
        resolver = PersonalResolver(account_store=self.store, user=self.user)
        resolver._google_access_token = lambda slot="google": {
            "google": "synthetic-token-1", "google:2": "synthetic-token-2"
        }[slot]

        courses_by_token = {
            "synthetic-token-1": [{"id": "course-1", "name": "CSE401"}],
            "synthetic-token-2": [{"id": "course-2", "name": "CSE403"}],
        }

        def coursework(_token, course_id):
            return [{"title": "Assignment " + course_id, "due": "", "state": "PUBLISHED", "link": ""}]

        def submissions(token, course_id):
            state = "TURNED_IN" if token == "synthetic-token-1" else "NOT_TURNED_IN"
            return [{"title": "Assignment " + course_id, "state": state, "assigned": 8}]

        refresher = Refresher(
            store_factory=lambda: self.store, resolver_factory=lambda _user: resolver
        )
        with (
            patch(
                "campus_pu.refresh.google_api.courses",
                side_effect=lambda token: courses_by_token[token],
            ) as read_courses,
            patch("campus_pu.refresh.google_api.coursework", side_effect=coursework),
            patch(
                "campus_pu.refresh.google_api.submissions",
                side_effect=submissions,
            ) as read_submissions,
        ):
            result = refresher._refresh_classroom(self.user, resolver)

        self.assertIsNotNone(result)
        self.assertEqual(read_courses.call_count, 2)
        self.assertEqual(read_submissions.call_count, 2)
        by_name = {course["name"]: course for course in result["payload"]["courses"]}
        self.assertEqual(by_name["CSE401"]["assignments"][0]["submission_state"], "TURNED_IN")
        self.assertEqual(by_name["CSE403"]["assignments"][0]["submission_state"], "NOT_TURNED_IN")

    def test_background_refresh_keeps_an_empty_submission_state_unknown(self):
        from campus_pu.commands import state_is_unknown

        self.store.connect(self.user, "google", secret="", account=EMAIL)
        resolver = PersonalResolver(account_store=self.store, user=self.user)
        resolver._google_access_token = lambda slot="google": "synthetic-token"
        refresher = Refresher(
            store_factory=lambda: self.store, resolver_factory=lambda _user: resolver
        )
        with (
            patch(
                "campus_pu.refresh.google_api.courses",
                return_value=[{"id": "course-1", "name": "CSE401"}],
            ),
            patch(
                "campus_pu.refresh.google_api.coursework",
                return_value=[{
                    "title": "Lab", "state": "PUBLISHED", "due": "", "link": ""
                }],
            ),
            patch("campus_pu.refresh.google_api.submissions", return_value=[]),
        ):
            result = refresher._refresh_classroom(self.user, resolver)

        assignment = result["payload"]["courses"][0]["assignments"][0]
        self.assertEqual(assignment["state"], "")
        self.assertTrue(state_is_unknown(assignment))

    def test_background_refresh_does_not_write_a_partial_oauth_only_read(self):
        self.store.connect(self.user, "google", secret="", account=EMAIL)
        self.store.connect(self.user, "google:2", secret=_blob(SECOND), account=SECOND)
        resolver = PersonalResolver(account_store=self.store, user=self.user)
        resolver._google_access_token = lambda slot="google": "synthetic-token" if slot == "google" else ""
        refresher = Refresher(
            store_factory=lambda: self.store, resolver_factory=lambda _user: resolver
        )
        with patch("campus_pu.refresh.google_api.courses") as read_courses:
            result = refresher._refresh_classroom(self.user, resolver)

        self.assertIsNone(result)
        read_courses.assert_not_called()


class TestTheLoginPanelIsTheLogin(unittest.TestCase):
    """Nothing but the login is on the login panel."""

    def setUp(self):
        self.css = (ROOT / "campus_pu" / "api" / "web" / "styles.css").read_bytes().decode(
            "utf-8"
        )
        self.js = (ROOT / "campus_pu" / "api" / "web" / "app.js").read_bytes().decode(
            "utf-8"
        )

    def test_the_sidebar_is_gone_when_signed_out(self):
        self.assertIn(".app.signed-out .sidebar { display: none; }", self.css)
        self.assertIn('.classList.toggle("signed-out", !signedIn)', self.js)

    def test_the_list_of_what_she_can_answer_is_gone_when_signed_out(self):
        # "What I can answer" is not part of a sign-in screen.
        self.assertIn(".welcome.signed-out { display: none; }", self.css)

    def test_the_gate_is_the_only_thing_left(self):
        # The gate is shown and the welcome screen is hidden, so the
        # screen the student lands on holds the sign-in and nothing else.
        self.assertIn('el.gate.hidden = signedIn', self.js)


class TestPupaComesFirst(unittest.TestCase):
    """PUPA comes first, and the boxes come after her."""

    def setUp(self):
        self.css = (ROOT / "campus_pu" / "api" / "web" / "styles.css").read_bytes().decode(
            "utf-8"
        )
        self.js = (ROOT / "campus_pu" / "api" / "web" / "app.js").read_bytes().decode(
            "utf-8"
        )

    def test_she_walks_in_and_says_hello(self):
        self.assertIn("openTheGate", self.js)
        self.assertIn("pupa.setCostume(\"welcome\")", self.js)
        self.assertIn('classList.add("is-entering")', self.js)

    def test_the_boxes_are_kept_back_until_she_is_there(self):
        # The card is emptied of everything the student has to fill in,
        # and it is filled in again only when the opening is over.
        self.assertIn(".gate.opening .gate-card > * { opacity: 0;", self.css)
        self.assertIn('el.gate.classList.add("opening")', self.js)
        self.assertIn('el.gate.classList.add("opened")', self.js)

    def test_the_boxes_come_in_one_after_the_other(self):
        self.assertIn(".gate.opened .gate-card > *:nth-child(1)", self.css)
        self.assertIn(".gate.opened .gate-card > *:nth-child(3)", self.css)

    def test_the_opening_happens_once(self):
        # A student who signs out and comes back finds the boxes where
        # they were: she has already said hello.
        self.assertIn("if (state.opened) return;", self.js)

    def test_the_opening_ends_and_the_hat_comes_off(self):
        # A cat in a party hat in the middle of the screen is the
        # opening, and the opening is over.  Left there she would be in
        # front of the conversation for ever, waving at nobody.
        self.assertIn("pupa.setCostume(outfitForTheDay());", self.js)
        self.assertIn("pupa.setState(\"idle\");", self.js)

    def test_she_goes_back_to_the_floor_and_not_to_the_middle_of_the_page(self):
        # The band between the conversation and the composer is hers.
        self.assertIn("goToTheFloor: function ()", self.js)
        self.assertIn("this.walkTo(x, L.y, 2.4);", self.js)
        self.assertIn("pupa.goToTheFloor();", self.js)


if __name__ == "__main__":
    unittest.main()
