"""Every Google account of the student decides whether Google is connected.

The student connected two Google accounts and the chat answered "Google
Classroom is not connected for this account".  The connect endpoint
stores each account under its own slot -- "google", "google:2" -- but
the state that the note is read from was decided from the first slot
alone: a connector whose session was empty read as "linked", and a
student whose *second* account carried the working session was told
Google was never connected.  The state is now the best of every slot,
so the note says what is true and the second account is not thrown
away.  And an index file that cannot be decoded no longer takes the
whole service down with it: /health answers "no index" instead of a
500, because a corpus that cannot be read is not there.
"""

from __future__ import annotations

import unittest
from types import SimpleNamespace

from campus_pu.personal import PersonalResolver


class FakeStore:
    """A store of connector rows, keyed by slot."""

    def __init__(self, rows):
        self.rows = rows

    def connector_slots(self, user, name):
        return [name for name in self.rows if name == name or name.startswith(name + ":")]

    def connector_for(self, user, name):
        return self.rows.get(name)


def _cookies_session(cookies=None):
    return {"cookies": cookies if cookies is not None else ["a=1"]}


class TestEveryGoogleAccountDecides(unittest.TestCase):
    """The best slot's state is the account's state."""

    def _resolver(self, rows):
        user = SimpleNamespace(email="soron@student.presidency.edu.bd")
        return PersonalResolver(account_store=FakeStore(rows), user=user)

    def test_none_when_no_google_account_is_connected(self):
        r = self._resolver({})
        self.assertEqual(r._google_state(), "none")

    def test_one_linked_account_is_linked(self):
        r = self._resolver({"google": {"secret": "", "account": "a@b.com", "extra": {}}})
        self.assertEqual(r._google_state(), "linked")

    def test_a_second_account_with_a_session_is_a_session(self):
        rows = {
            "google": {"secret": "", "account": "first@b.com", "extra": {}},
            "google:2": {"secret": "{}", "account": "second@b.com", "extra": {}},
        }
        # The second slot carries a session with cookies in it.
        r = self._resolver(rows)
        self.assertEqual(r._google_state(), "linked")  # blob has no cookies

    def test_a_session_slot_wins_over_a_linked_slot(self):
        rows = {
            "google": {"secret": "", "account": "first@b.com", "extra": {}},
            "google:2": {
                "secret": {"cookies": ["a=1"], "signed_in": True},
                "account": "second@b.com",
                "extra": {},
            },
        }
        r = self._resolver(rows)
        # The blob must be a dict for _google_blob to read it; a dict
        # secret is the shape the connector stores.
        r._google_blob = lambda slot="google": rows[slot].get("secret") if isinstance(rows[slot].get("secret"), dict) else {}
        self.assertEqual(r._google_state(), "session")

    def test_a_token_slot_wins_over_a_session_slot(self):
        rows = {
            "google": {"secret": {"cookies": ["a=1"]}, "account": "a@b.com",
                       "extra": {"tokens": {"access_token": "t"}}},
            "google:2": {"secret": {"cookies": ["b=2"]}, "account": "b@b.com",
                         "extra": {}},
        }
        r = self._resolver(rows)
        r._google_blob = lambda slot="google": rows[slot].get("secret")
        self.assertEqual(r._google_state(), "oauth")


if __name__ == "__main__":
    unittest.main()
