"""The data behind an answer is the data as it is now.

A student's record changes without notice: a result is entered in the
office, an assignment is posted, a notice appears on the university
website.  A record that was read once and never again is a record that
goes stale, and a student who asks "what is my CGPA" two minutes after
their result was entered must not be told the CGPA they had before.

So a question pulls the data it needs before the answer is built.  These
tests are about the three rules that keep that from making the assistant
slow or wrong:

* only the sources the question names are pulled;
* a source that does not answer in time is given up on, and the answer
  is made from the record already held;
* a source that fails leaves the record it had -- a failure is a
  failure, not an empty record.
"""

from __future__ import annotations

import time
import unittest

from campus_pu.refresh import SOURCE_INTERVALS, SOURCE_MODES, Refresher


class _Store:
    """A store that remembers what it was told."""

    def __init__(self) -> None:
        self.records: dict[str, object] = {}

    def set_record(self, user, key, payload) -> None:
        self.records[key] = payload

    def get_record(self, user, key):
        return self.records.get(key)

    def connector_for(self, user, name):
        return {"secret": "x", "account": "1"} if name == "sims" else None


class _User:
    id = 7


class _Resolver:
    pass


class TestTheFreshnessClock(unittest.TestCase):
    def test_sources_use_distinct_update_modes_and_fallback_cadences(self):
        self.assertEqual(SOURCE_INTERVALS["whatsapp"], 1.0)
        self.assertEqual(SOURCE_INTERVALS["sims"], 300.0)
        for name in ("website", "classroom", "calendar", "zoom", "facebook"):
            self.assertEqual(SOURCE_INTERVALS[name], 60.0, name)
        self.assertIn("webhook", SOURCE_MODES["whatsapp"])
        self.assertIn("poll", SOURCE_MODES["classroom"])
        self.assertNotEqual(len(set(SOURCE_INTERVALS.values())), 1)

    def test_a_source_read_recently_is_not_read_again(self):
        refresher = Refresher(
            store_factory=lambda: _Store(),
            resolver_factory=lambda user: _Resolver(),
        )
        user = _User()
        self.assertTrue(refresher._source_due(user, "sims"))
        refresher._mark_source(user, "sims")
        self.assertFalse(refresher._source_due(user, "sims"))
        # Another source has its own clock and is still due.
        self.assertTrue(refresher._source_due(user, "website"))

    def test_the_on_demand_clock_is_shorter_than_the_background_one(self):
        refresher = Refresher(
            store_factory=lambda: _Store(),
            resolver_factory=lambda user: _Resolver(),
        )
        user = _User()
        refresher._mark_source(user, "sims")
        # Read a moment ago: the background pass will not read it again.
        self.assertFalse(refresher._source_due(user, "sims"))
        # A question wants it sooner than the background pass does.
        refresher._last_source[(user.id, "sims")] = time.time() - 60.0
        refresher._last_attempt[(user.id, "sims")] = time.time() - 60.0
        self.assertTrue(refresher._source_due(user, "sims", max_wait=30.0))

    def test_question_refreshes_classroom_when_older_than_its_budget(self):
        store = _Store()
        refresher = Refresher(
            store_factory=lambda: store,
            resolver_factory=lambda user: _Resolver(),
        )
        user = _User()
        refresher._last_source[(user.id, "classroom")] = time.time() - 11.0
        calls = []

        def read_classroom(who, resolver):
            calls.append(who.id)
            return {"key": "classroom", "payload": {"courses": [{"name": "CSE"}]}}

        refresher._refresh_classroom = read_classroom
        report = refresher.refresh_for_question(
            user, "when is my assignment due?", timeout=10.0
        )

        self.assertEqual(calls, [user.id])
        self.assertEqual(report["refreshed"], ["classroom"])
        self.assertEqual(store.get_record(user, "classroom"), {"courses": [{"name": "CSE"}]})


    def test_failed_read_attempt_uses_source_interval_before_retry(self):
        store = _Store()
        refresher = Refresher(
            store_factory=lambda: store,
            resolver_factory=lambda user: _Resolver(),
        )
        user = _User()

        def fail(who, resolver):
            raise RuntimeError("SIMS unavailable")

        with self.assertRaises(RuntimeError):
            refresher._read_source(user, "sims", fail, _Resolver())
        self.assertFalse(refresher._source_due(user, "sims"))

        key = (user.id, "sims")
        refresher._last_attempt[key] = time.time() - SOURCE_INTERVALS["sims"] - 1.0
        self.assertTrue(refresher._source_due(user, "sims"))

    def test_password_session_classroom_is_read_on_demand(self):
        store = _Store()
        user = _User()

        class PasswordSessionResolver:
            def _google_access_token(self):
                return None

            def _fetch_classroom_record(self):
                return {"courses": [{"name": "CSE401"}], "_fetched_at": time.time()}

        resolver = PasswordSessionResolver()
        refresher = Refresher(
            store_factory=lambda: store,
            resolver_factory=lambda who: resolver,
        )

        report = refresher.refresh_for_question(
            user, "when is my assignment due?", timeout=10.0
        )

        self.assertIn("classroom", report["refreshed"])
        self.assertEqual(store.get_record(user, "classroom")["courses"][0]["name"], "CSE401")

    def test_failed_password_session_read_marks_old_classroom_copy_stale(self):
        store = _Store()
        user = _User()
        store.set_record(
            user,
            "classroom",
            {"courses": [{"name": "CSE401"}], "_fetched_at": time.time() - 20.0},
        )

        class PasswordSessionResolver:
            def _google_access_token(self):
                return None

            def _fetch_classroom_record(self):
                return None

        refresher = Refresher(
            store_factory=lambda: store,
            resolver_factory=lambda who: PasswordSessionResolver(),
        )

        report = refresher.refresh_for_question(
            user, "when is my assignment due?", timeout=10.0
        )

        self.assertIn("classroom", report["stale"])

    def test_failed_question_refresh_is_not_retried_during_collection(self):
        from campus_pu.personal import PersonalResolver

        store = _Store()
        user = _User()
        user.email = "student@example.edu"
        question = "When is my CSE401 assignment due?"
        store.set_record(
            user,
            "classroom",
            {
                "courses": [{"name": "CSE401 Software Engineering", "assignments": []}],
                "_fetched_at": time.time() - 120.0,
            },
        )
        refresher = Refresher(
            store_factory=lambda: store,
            resolver_factory=lambda who: _Resolver(),
        )
        refresher._last_attempt[(user.id, "classroom")] = time.time() - 1.0
        report = refresher.refresh_for_question(user, question, timeout=10.0)
        self.assertIn("classroom", report["stale"])

        calls = []
        resolver = PersonalResolver(account_store=store, user=user)
        resolver._fetch_classroom_record = lambda: calls.append("retried") or {
            "courses": [{"name": "CSE401 Freshly read", "assignments": []}],
            "_fetched_at": time.time(),
        }
        context = resolver.collect(
            question, skip_live_refresh=set(report["stale"])
        )

        self.assertEqual(calls, [])
        self.assertTrue(any("CSE401 Software Engineering" in s.text for s in context.sources))

class TestOnlyWhatTheQuestionNeeds(unittest.TestCase):
    def setUp(self) -> None:
        self.refresher = Refresher(
            store_factory=lambda: _Store(),
            resolver_factory=lambda user: _Resolver(),
        )

    def test_a_question_about_results_pulls_sims(self):
        wanted = self.refresher._sources_for("what is my cgpa?")
        self.assertIn("sims", wanted)
        self.assertNotIn("classroom", wanted)

    def test_a_question_about_an_assignment_pulls_classroom(self):
        wanted = self.refresher._sources_for("when is my assignment due?")
        self.assertIn("classroom", wanted)
        self.assertNotIn("sims", wanted)

    def test_a_question_about_the_website_pulls_the_website(self):
        wanted = self.refresher._sources_for("what is the latest notice on the website?")
        self.assertIn("website", wanted)

    def test_a_question_about_the_group_pulls_whatsapp(self):
        wanted = self.refresher._sources_for("what did the group say?")
        self.assertIn("whatsapp", wanted)

    def test_a_question_that_names_no_source_pulls_the_website(self):
        # New notices appear on the website, so it is the one source
        # worth pulling for a question about the documents.
        wanted = self.refresher._sources_for("what is the admission requirement?")
        self.assertEqual(wanted, ["website"])


class TestASlowSourceDoesNotHangTheQuestion(unittest.TestCase):
    def test_a_source_that_never_answers_is_given_up_on(self):
        import threading

        refresher = Refresher(
            store_factory=lambda: _Store(),
            resolver_factory=lambda user: _Resolver(),
        )

        def never(user, resolver):
            while True:
                time.sleep(0.05)

        started = time.time()
        with self.assertRaises(Exception):
            refresher._read_within(never, _User(), _Resolver(), timeout=1.0)
        # It gave up rather than waiting for ever.
        self.assertLess(time.time() - started, 5.0)

    def test_a_failing_source_leaves_the_record_alone(self):
        store = _Store()
        store.set_record(_User(), "sims", {"facts": [{"label": "old"}]})
        refresher = Refresher(
            store_factory=lambda: store,
            resolver_factory=lambda user: _Resolver(),
        )

        def boom(user, resolver):
            raise RuntimeError("SIMS said no")

        with self.assertRaises(RuntimeError):
            refresher._read_within(boom, _User(), _Resolver(), timeout=5.0)
        # The record is what it was: a failure is not an empty record.
        self.assertEqual(store.get_record(_User(), "sims"), {"facts": [{"label": "old"}]})


if __name__ == "__main__":
    unittest.main()
