"""A record read a moment ago is not signed in for again.

A personal question took twenty to thirty seconds, and almost all of
it was spent signing in to SIMS twice for the same pages: once by the
refresher, which pulls before the answer is built, and once by the
resolver, which read live when it collected the evidence.  The
question after that signed in a third time.

So a reading that is **fresh** -- read within the source's own
interval -- is used as it stands, and a reading older than that is
read live again, as it always was.  And when the live reading fails,
the student is told they are reading an older reading, which is the
honesty the old rule was protecting.

Run:
    python run_tests.py
"""

from __future__ import annotations

import tempfile
import time
import unittest
from pathlib import Path

from campus_pu.accounts import AccountStore
from campus_pu.personal import PersonalResolver
from campus_pu.refresh import SOURCE_INTERVALS


def make_store() -> AccountStore:
    folder = Path(tempfile.mkdtemp())
    return AccountStore(folder / "accounts.db", master_key=folder / "master.key")


def make_user(store: AccountStore):
    user = store.create_user(
        name="Soron", email="s@pu.edu.bd", password="hunter2hunter2"
    )
    store.connect(user, "sims", secret="p", account="soron")
    return user


def attendance_payload(fetched_at: float) -> dict:
    return {
        "facts": [
            {
                "section": "attendance",
                "label": "Attendance",
                "value": "87 percent",
                "source": "soron",
            }
        ],
        "_fetched_at": fetched_at,
    }


class CountingResolver(PersonalResolver):
    """A resolver that counts how often it signs in."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.sign_ins = 0

    def _live_sims_record(self):
        self.sign_ins += 1
        return attendance_payload(time.time())


class TestAFreshRecordIsNotReadAgain(unittest.TestCase):
    def setUp(self):
        self.store = make_store()
        self.user = make_user(self.store)

    def tearDown(self):
        self.store.close()

    def test_a_record_read_a_moment_ago_is_used_as_it_stands(self):
        self.store.set_record(self.user, "sims", attendance_payload(time.time() - 5))
        resolver = CountingResolver(account_store=self.store, user=self.user)
        context = resolver.collect("What is my attendance?")
        self.assertEqual(resolver.sign_ins, 0, "it signed in for a fresh record")
        self.assertTrue(context.sources)
        self.assertIn("87 percent", context.sources[0].text)

    def test_the_next_question_reuses_it_too(self):
        self.store.set_record(self.user, "sims", attendance_payload(time.time() - 5))
        first = CountingResolver(account_store=self.store, user=self.user)
        first.collect("What is my attendance?")
        second = CountingResolver(account_store=self.store, user=self.user)
        second.collect("What is my attendance?")
        self.assertEqual(first.sign_ins + second.sign_ins, 0)

    def test_a_record_older_than_its_interval_is_read_live(self):
        """A reading older than the source's own interval is not trusted."""
        old = time.time() - SOURCE_INTERVALS["sims"] - 60
        self.store.set_record(self.user, "sims", attendance_payload(old))
        resolver = CountingResolver(account_store=self.store, user=self.user)
        context = resolver.collect("What is my attendance?")
        self.assertEqual(resolver.sign_ins, 1, "a stale record was trusted")
        self.assertTrue(context.sources)

    def test_an_absent_record_is_read_live(self):
        resolver = CountingResolver(account_store=self.store, user=self.user)
        context = resolver.collect("What is my attendance?")
        self.assertEqual(resolver.sign_ins, 1)
        self.assertTrue(context.sources)

    def test_a_record_one_read_per_question_while_it_is_fresh(self):
        """Within one question, the record is read once -- as before."""
        resolver = CountingResolver(account_store=self.store, user=self.user)
        resolver.collect("What is my attendance?")
        self.assertEqual(resolver.sign_ins, 1)


class TestAStaleAnswerStillSaysSo(unittest.TestCase):
    """The honesty the old rule protected must not be lost."""

    def setUp(self):
        self.store = make_store()
        self.user = make_user(self.store)

    def tearDown(self):
        self.store.close()

    def test_a_failed_live_reading_says_it_is_older(self):
        old = time.time() - SOURCE_INTERVALS["sims"] - 60
        self.store.set_record(self.user, "sims", attendance_payload(old))

        calls = []

        def fetch(credentials):
            calls.append(credentials["account"])
            raise RuntimeError("SIMS is down")

        resolver = PersonalResolver(
            account_store=self.store, user=self.user, fetch_sims=fetch
        )
        context = resolver.collect("What is my attendance?")
        self.assertEqual(len(calls), 1, "the stale record was trusted without a live read")
        self.assertTrue(
            any("older reading" in note for note in context.notes),
            "the student was not told they are reading an older reading",
        )
        self.assertTrue(context.sources, "the kept copy was not used")


if __name__ == "__main__":
    unittest.main()
