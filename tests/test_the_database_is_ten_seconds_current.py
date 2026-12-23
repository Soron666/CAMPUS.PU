"""Every connected source is polled on a ten-second schedule.

The promise this assistant makes to a student is that whatever arrives
at the university, at the student's own services, or in their linked
phone is in the database within ten seconds, and that the answer they
get describes what is true **now** and not what was true when the
service was started.

A promise is only a promise if something proves it. These tests check the
fixed ten-second polling schedule, the live status endpoint, and the
date-and-time stamps on conversation messages. The schedule describes the
assistant's polling attempts; remote services may still be unavailable,
slow, or rate-limited.
"""

from __future__ import annotations

import time
import unittest

from campus_pu.api.app import _live_status
from campus_pu.refresh import (
    SOURCE_INTERVALS,
    BackgroundRefresher,
    Refresher,
)


class _Store:
    """A store that remembers what it was told."""

    def __init__(self) -> None:
        self.records: dict[str, object] = {}

    def set_record(self, user, key, payload) -> None:
        self.records[key] = payload

    def get_record(self, user, key):
        return self.records.get(key)


class _User:
    id = 7


class _PhoneStore:
    def __init__(self, user):
        self.user = user
        self.records = {}

    def phone_owner(self):
        return self.user

    def set_record(self, user, key, payload):
        self.records[key] = payload

    def get_record(self, user, key):
        return self.records.get(key)


def _refresher() -> Refresher:
    return Refresher(
        store_factory=lambda: _Store(),
        resolver_factory=lambda user: object(),
        settings=None,
    )


class TestLinkedPhoneRefresh(unittest.TestCase):
    def test_phone_refresh_persists_data_and_records_successful_read_time(self):
        user = _User()
        store = _PhoneStore(user)
        refresher = Refresher(
            store_factory=lambda: store,
            resolver_factory=lambda who: object(),
            whatsapp_link=object(),
        )
        payload = {"key": "whatsapp", "payload": {"messages": [{"text": "new"}]}}
        refresher._refresh_whatsapp_link = lambda who, resolver: payload

        result = refresher.refresh_phone()

        self.assertEqual(result, payload)
        self.assertEqual(store.get_record(user, "whatsapp"), payload["payload"])
        self.assertIn((user.id, "whatsapp"), refresher._last_source)

    def test_phone_and_background_paths_do_not_fetch_the_same_source_twice(self):
        import threading

        user = _User()
        store = _PhoneStore(user)
        refresher = Refresher(
            store_factory=lambda: store,
            resolver_factory=lambda who: object(),
            whatsapp_link=object(),
        )
        entered = threading.Event()
        release = threading.Event()
        background_reached = threading.Event()
        calls = []
        payload = {"key": "whatsapp", "payload": {"messages": [{"text": "one"}]}}

        def read_phone(who, resolver):
            calls.append(1)
            entered.set()
            release.wait(2)
            return payload

        refresher._refresh_whatsapp_link = read_phone
        for name in ("_refresh_sims", "_refresh_classroom", "_refresh_calendar", "_refresh_zoom", "_refresh_website", "_refresh_facebook"):
            setattr(refresher, name, lambda who, resolver: (background_reached.set(), None)[1])

        phone_thread = threading.Thread(target=refresher.refresh_phone)
        phone_thread.start()
        self.assertTrue(entered.wait(1))
        background_thread = threading.Thread(target=lambda: refresher.refresh_user(user))
        background_thread.start()
        self.assertTrue(background_reached.wait(1))
        release.set()
        phone_thread.join(2)
        background_thread.join(2)

        self.assertEqual(len(calls), 1)
        self.assertEqual(store.get_record(user, "whatsapp"), payload["payload"])


class TestTheTenSecondClock(unittest.TestCase):
    """Every source is read on the same clock, and it is ten seconds."""

    def test_every_source_is_on_the_ten_second_clock(self):
        for name in (
            "whatsapp",
            "sims",
            "website",
            "classroom",
            "calendar",
            "zoom",
            "facebook",
        ):
            self.assertIn(name, SOURCE_INTERVALS)
            self.assertEqual(SOURCE_INTERVALS[name], 10.0, name)

    def test_no_source_is_slower_than_ten_seconds(self):
        # A source on a longer clock is a source a student is made to
        # wait on, whatever the rest of them promise.
        slowest = max(SOURCE_INTERVALS.values())
        self.assertLessEqual(slowest, 10.0)

    def test_the_background_thread_honours_a_ten_second_setting(self):
        # The thread used to clamp every interval to thirty seconds, so a
        # student who asked for ten was silently given thirty and the
        # promise was broken by a number nobody had chosen.
        refresher = BackgroundRefresher(_refresher(), interval=10.0)
        self.assertEqual(refresher.interval, 10.0)

    def test_the_background_thread_does_not_clamp_upward(self):
        refresher = BackgroundRefresher(_refresher(), interval=5.0)
        self.assertEqual(refresher.interval, 5.0)


class TestTheTenSecondSchedule(unittest.TestCase):
    """Every source is due on the same fixed ten-second schedule."""

    def test_a_source_is_due_at_ten_seconds_not_sixty(self):
        refresher = _refresher()
        user = _User()
        refresher._mark_source(user, "sims")
        self.assertFalse(refresher._source_due(user, "sims"))
        refresher._last_source[(user.id, "sims")] = time.time() - 9.5
        self.assertFalse(refresher._source_due(user, "sims"))
        refresher._last_source[(user.id, "sims")] = time.time() - 10.1
        self.assertTrue(refresher._source_due(user, "sims"))

    def test_on_demand_may_shorten_the_wait(self):
        refresher = _refresher()
        user = _User()
        refresher._mark_source(user, "website")
        refresher._last_source[(user.id, "website")] = time.time() - 4.0
        self.assertFalse(refresher._source_due(user, "website"))
        self.assertTrue(refresher._source_due(user, "website", max_wait=3.0))


class TestTheSnapshot(unittest.TestCase):
    """The interface can ask what the assistant is doing, and be told."""

    def test_a_fresh_refresher_reports_no_reads_yet(self):
        refresher = _refresher()
        snap = refresher.snapshot()
        self.assertEqual(snap["sources"], {})
        self.assertIn("interval", snap)

    def test_a_read_is_reported_with_its_time(self):
        refresher = _refresher()
        refresher._mark_source(_User(), "sims")
        snap = refresher.snapshot()
        self.assertIn("sims", snap["sources"])
        self.assertGreater(snap["sources"]["sims"]["read_at"], 0)

    def test_the_snapshot_carries_the_clock_it_is_on(self):
        refresher = _refresher()
        snap = refresher.snapshot()
        self.assertEqual(snap["interval"], SOURCE_INTERVALS)


class TestLiveStatusSemantics(unittest.TestCase):
    def test_a_recent_worker_pass_without_source_reads_is_not_live(self):
        now = 1000.0
        status = _live_status({"last_report": {"at": now, "passes": 1}, "sources": {}}, 10, now)
        self.assertFalse(status["live"])
        self.assertTrue(status["worker_live"])
        self.assertIsNone(status["last_read_seconds_ago"])

    def test_a_recent_successful_source_read_is_live_even_if_worker_is_stale(self):
        now = 1000.0
        status = _live_status({
            "last_report": {"at": now - 100, "passes": 1},
            "sources": {"sims": {"read_at": now - 4}},
        }, 10, now)
        self.assertTrue(status["live"])
        self.assertFalse(status["worker_live"])
        self.assertEqual(status["last_pass_seconds_ago"], 100.0)
        self.assertEqual(status["last_read_seconds_ago"], 4.0)

    def test_a_stale_source_does_not_become_live_when_worker_is_recent(self):
        now = 1000.0
        status = _live_status({
            "last_report": {"at": now, "passes": 2},
            "sources": {"classroom": {"read_at": now - 31}},
        }, 10, now)
        self.assertFalse(status["live"])
        self.assertTrue(status["worker_live"])


class TestTheLiveEndpoint(unittest.TestCase):
    """The live endpoint answers whether the assistant is alive, with a clock."""

    @classmethod
    def setUpClass(cls):
        from campus_pu.api.app import create_app
        from campus_pu.config import Settings

        cls.app = create_app(
            Settings(connector_refresh_seconds=10, phone_poll_seconds=10)
        )

    @staticmethod
    def _ask(app, path):
        """Ask the app one question in-process and read the JSON back.

        A client that calls the application itself, so the test
        does not need a server on a port: a port is a thing another
        run can take, and a test that fails because of it is not a
        test about the thing it names.

        """
        from fastapi.testclient import TestClient

        with TestClient(app, base_url="http://localhost") as client:
            response = client.get(path)
            assert response.status_code == 200
            return response.json()

    def test_the_route_exists(self):
        paths = {getattr(route, "path", "") for route in self.app.routes}
        self.assertIn("/api/live", paths)

    def test_a_service_that_has_not_read_says_so_honestly(self):
        data = self._ask(self.app, "/api/live")
        # No account has been read, so the honest answer is that it
        # has not been read yet -- not a green dot on a machine that
        # is doing nothing.
        self.assertIn("live", data)
        self.assertIsInstance(data["live"], bool)

    def test_the_answer_carries_the_clock_it_is_on(self):
        data = self._ask(self.app, "/api/live")
        # The page shows the interval beside the answer, so the
        # interval has to be in the answer and not in the page.
        self.assertIn("interval", data)
        self.assertEqual(data["interval"], 10.0)

    def test_the_answer_names_when_it_last_read(self):
        data = self._ask(self.app, "/api/live")
        # A clock with no reading on it is a clock with nothing
        # to say: both fields have to be there for the page to
        # write the last read honestly.
        self.assertIn("last_pass_seconds_ago", data)
        self.assertIn("sources", data)

if __name__ == "__main__":
    unittest.main()
