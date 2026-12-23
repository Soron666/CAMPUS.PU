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

from campus_pu.refresh import SOURCE_INTERVALS, Refresher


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
    def test_every_source_runs_on_the_ten_second_clock(self):
        # The promise is ten seconds, and a promise that holds for some
        # sources and not others is not a promise.  WhatsApp used to be
        # read every minute and Facebook every ten, so a student asking
        # "what did the group say" waited up to a minute for an answer
        # about the last minute.  Every source now shares one clock, and
        # every source is actually polled on this schedule; remote services
        # may still be slow or rate-limited.
        for name in ("whatsapp", "sims", "website", "classroom",
                     "calendar", "zoom", "facebook"):
            self.assertEqual(
                SOURCE_INTERVALS[name], 10.0, name + " is not on the ten-second clock"
            )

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
        self.assertTrue(refresher._source_due(user, "sims", max_wait=30.0))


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
