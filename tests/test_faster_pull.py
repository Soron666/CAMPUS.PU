import threading
import time
import unittest
from types import SimpleNamespace

from campus_pu.refresh import Refresher


class Fake(Refresher):
    def __init__(self):
        self._lock = threading.RLock()
        self._last = {}
        self._last_source = {}
        self._last_attempt = {}
        self._source_locks = {}
        self._store_factory = lambda: SimpleNamespace(set_record=lambda *a: None)
        self.resolver_factory = lambda user: None

    def _slow(self, *a):
        time.sleep(0.4)
        return {"key": "k", "payload": {}}

    _refresh_sims = _refresh_classroom = _refresh_website = _slow
    _refresh_calendar = _refresh_zoom = _refresh_facebook = _slow
    _refresh_whatsapp_link = _slow


class TestFasterPull(unittest.TestCase):
    def timed(self, question):
        started = time.perf_counter()
        report = Fake().refresh_for_question(SimpleNamespace(id=1), question)
        return time.perf_counter() - started, report

    def test_a_document_question_does_not_wait(self):
        self.assertLess(self.timed("what is the library fine")[0], 0.2)

    def test_a_website_question_still_waits_for_the_website(self):
        self.assertEqual(self.timed("any new notice?")[1]["refreshed"], ["website"])

    def test_two_sources_are_read_together(self):
        elapsed, report = self.timed("my cgpa and assignment")
        self.assertLess(elapsed, 0.7)
        self.assertEqual(report["refreshed"], ["sims", "classroom"])
