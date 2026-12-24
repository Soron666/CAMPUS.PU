"""API tests.

Skipped automatically when the test client cannot be built (httpx missing).
"""

from __future__ import annotations

import json
import socket
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from campus_pu.config import Settings
from campus_pu.corpus.pipeline import build_corpus

try:
    from fastapi.testclient import TestClient

    HAS_CLIENT = True
except Exception:  # pragma: no cover - depends on the environment
    HAS_CLIENT = False


@unittest.skipUnless(HAS_CLIENT, "fastapi test client is not available")
class TestApi(unittest.TestCase):
    def setUp(self):
        self._tmp = TemporaryDirectory()
        self.root = Path(self._tmp.name)

        corpus = self.root / "corpus"
        corpus.mkdir()
        (corpus / "calendar.txt").write_text(
            "The library opens at nine in the morning and closes at eight in the evening.",
            encoding="utf-8",
        )

        self.settings = Settings.from_env(root=self.root)
        self.settings.embedding_backend = "hash"
        self.settings.llm_provider = "extractive"
        build_corpus(self.settings)

        from campus_pu.api.app import create_app

        self.client = TestClient(create_app(self.settings), base_url="http://localhost")

    def tearDown(self):
        self._tmp.cleanup()

    def test_root_serves_the_chat_interface(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("text/html", response.headers["content-type"])
        self.assertIn("CAMPUS.PU", response.text)

    def test_api_root_describes_the_service(self):
        response = self.client.get("/api")
        self.assertEqual(response.status_code, 200)
        self.assertIn("CAMPUS.PU", response.json()["name"])

    def test_static_assets_are_served(self):
        for path in ("/static/styles.css", "/static/app.js"):
            response = self.client.get(path)
            self.assertEqual(response.status_code, 200, path)
            self.assertTrue(response.text.strip(), path)

    def test_health(self):
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertTrue(body["indexed"])

    def test_health_reports_which_backend_will_answer(self):
        """A quiet fallback is a silent change of product.

        When the local model is not running, the extractive provider
        quotes the corpus.  That is a floor, not the product, and the
        interface has to be able to say which one is running.
        """

        response = self.client.get("/health")
        body = response.json()

        self.assertIn("provider", body)
        self.assertIn("model", body)
        self.assertEqual(body["provider"], "extractive")

    def test_the_asset_urls_carry_a_version(self):
        """A stale stylesheet is an interface styled by rules that are gone."""

        response = self.client.get("/")
        self.assertIn("/static/styles.css?v=", response.text)
        self.assertIn("/static/app.js?v=", response.text)

    def test_corpus(self):
        response = self.client.get("/corpus")
        self.assertEqual(response.status_code, 200)
        self.assertGreaterEqual(len(response.json()["documents"]), 1)

    def test_search(self):
        response = self.client.post("/search", json={"query": "library opening hours"})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["hits"])

    def test_ask(self):
        response = self.client.post("/ask", json={"question": "When does the library open?"})
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertIn("answer", body)
        self.assertIsInstance(body["refused"], bool)

    def test_ask_rejects_empty_question(self):
        response = self.client.post("/ask", json={"question": ""})
        self.assertEqual(response.status_code, 422)


@unittest.skipUnless(HAS_CLIENT, "fastapi test client is not available")
class TestChatEndpoint(unittest.TestCase):
    """The conversation surface, as the browser uses it."""

    def setUp(self):
        self._tmp = TemporaryDirectory()
        self.root = Path(self._tmp.name)

        corpus = self.root / "corpus"
        corpus.mkdir()
        (corpus / "cse.txt").write_text(
            "The BSc in CSE programme has 140 credit hours over 8 semesters. "
            "The tuition fee is 3000 taka per credit.",
            encoding="utf-8",
        )
        (corpus / "library.txt").write_text(
            "The library opens at nine in the morning and closes at eight in the evening. "
            "A late book costs fifty taka per day.",
            encoding="utf-8",
        )

        self.settings = Settings.from_env(root=self.root)
        self.settings.embedding_backend = "hash"
        self.settings.llm_provider = "extractive"
        build_corpus(self.settings)

        from campus_pu.api.app import create_app

        self.client = TestClient(create_app(self.settings), base_url="http://localhost")

    def tearDown(self):
        self._tmp.cleanup()

    def _events(self, **payload):
        body = {"question": "How many credit hours does the CSE programme have?",
                "session_id": "t1"}
        body.update(payload)
        response = self.client.post("/chat", json=body)
        self.assertEqual(response.status_code, 200)
        self.assertIn("text/event-stream", response.headers["content-type"])

        events = []
        for block in response.text.split("\n\n"):
            name = None
            data = []
            for line in block.splitlines():
                if line.startswith("event:"):
                    name = line[6:].strip()
                elif line.startswith("data:"):
                    data.append(line[5:].strip())
            if name and data:
                events.append((name, json.loads("\n".join(data))))
        return events

    def test_the_stream_starts_with_meta_and_ends_with_done(self):
        events = self._events()

        self.assertEqual(events[0][0], "meta")
        self.assertEqual(events[-1][0], "done")

    def test_the_meta_event_carries_the_sources(self):
        events = self._events()
        meta = events[0][1]

        self.assertTrue(meta["sources"])
        self.assertIn("label", meta["sources"][0])
        self.assertIn("snippet", meta["sources"][0])

    def test_the_done_event_carries_the_answer_and_its_citations(self):
        events = self._events()
        answer = events[-1][1]["answer"]

        self.assertIn("answer", answer)
        self.assertIn("refused", answer)
        self.assertIn("citations", answer)

    def test_the_conversation_is_remembered(self):
        self._events(question="How many credit hours does the CSE programme have?")
        self._events(question="What about the tuition fee?")

        response = self.client.get("/chat/history?session_id=t1")
        turns = response.json()["turns"]

        self.assertEqual(len(turns), 2)
        self.assertEqual(turns[0]["question"], "How many credit hours does the CSE programme have?")

    def test_a_direct_follow_up_restores_a_persisted_thread(self):
        from campus_pu.api.app import create_app

        email = "thread@example.com"
        session_id = "restored-thread"
        with self.client as first:
            signup = first.post(
                "/signup",
                json={"name": "Student", "email": email, "password": "hunter2hunter2"},
            )
            self.assertLess(signup.status_code, 400, signup.text)
            initial = first.post(
                "/chat",
                json={
                    "question": "How many credit hours does the CSE programme have?",
                    "session_id": session_id,
                },
            )
            self.assertEqual(initial.status_code, 200, initial.text)

        # A new service has an empty in-memory store.  No history request is
        # made before the follow-up; /chat itself must restore the account's
        # saved turns before building context.
        with TestClient(create_app(self.settings), base_url="http://localhost") as second:
            login = second.post(
                "/login",
                json={"email": email, "password": "hunter2hunter2"},
            )
            self.assertLess(login.status_code, 400, login.text)
            follow_up = second.post(
                "/chat",
                json={"question": "What about the tuition fee?", "session_id": session_id},
            )
            self.assertEqual(follow_up.status_code, 200, follow_up.text)
            turns = second.get(
                "/chat/history", params={"session_id": session_id}
            ).json()["turns"]

        self.assertEqual(len(turns), 2)
        self.assertEqual(
            turns[0]["question"],
            "How many credit hours does the CSE programme have?",
        )



    def test_a_follow_up_keeps_the_students_words_without_a_model(self):
        """With no model to rewrite the follow-up, the student's own
        words are asked -- not the previous question repeated.

        The extractive provider has no tailor model, so
        the_full_question returns '' and the old code path
        asked the previous question again.  The fix asks the literal
        follow-up instead.
        """
        self._events(
            question="How many credit hours does the CSE programme have?",
            session_id="fu-literal-words",
        )
        events = self._events(
            question="when?",
            session_id="fu-literal-words",
        )
        meta = events[0][1]
        self.assertEqual(meta["question"], "when?")

    def test_replace_drops_the_last_turn_instead_of_repeating_it(self):
        self._events(question="How many credit hours does the CSE programme have?")
        self._events(question="What about the tuition fee?", replace=True)

        response = self.client.get("/chat/history?session_id=t1")
        turns = response.json()["turns"]

        self.assertEqual(len(turns), 1)
        self.assertEqual(turns[0]["question"], "What about the tuition fee?")

    def test_sessions_are_separate(self):
        self._events(question="How many credit hours does the CSE programme have?", session_id="a")
        self._events(question="When does the library open?", session_id="b")

        first = self.client.get("/chat/history?session_id=a").json()["turns"]
        second = self.client.get("/chat/history?session_id=b").json()["turns"]

        self.assertEqual(len(first), 1)
        self.assertEqual(len(second), 1)
        self.assertNotEqual(first[0]["question"], second[0]["question"])

    def test_a_question_the_corpus_cannot_answer_is_refused(self):
        events = self._events(question="What is the wifi password?")
        answer = events[-1][1]["answer"]

        self.assertTrue(answer["refused"])
        self.assertIn("I could not find", answer["answer"])


class TestLiveStatus(unittest.TestCase):
    def test_each_source_uses_its_own_interval_and_modes_are_passed_through(self):
        from campus_pu.api.app import _live_status

        now = 1000.0
        modes = {"sims": "poll + on-demand", "whatsapp": "webhook/local bridge"}
        status = _live_status(
            {
                "interval": {"sims": 5, "whatsapp": 60},
                "modes": modes,
                "sources": {
                    "sims": {"read_at": now - 20},
                    "whatsapp": {"read_at": now - 20},
                },
            },
            10,
            now,
        )

        self.assertFalse(status["sources"]["sims"]["live"])
        self.assertTrue(status["sources"]["whatsapp"]["live"])
        self.assertEqual(status["sources"]["sims"]["interval_seconds"], 5)
        self.assertEqual(status["sources"]["whatsapp"]["interval_seconds"], 60)
        self.assertTrue(status["live"])  # At least one source is within its own window.
        self.assertEqual(status["modes"], modes)

    def test_unknown_source_interval_falls_back_to_the_numeric_interval(self):
        from campus_pu.api.app import _live_status

        now = 1000.0
        status = _live_status(
            {
                "interval": {"fast": 5},
                "sources": {
                    "fast": {"read_at": now - 20},
                    "legacy": {"read_at": now - 20},
                },
            },
            10,
            now,
        )

        self.assertFalse(status["sources"]["fast"]["live"])
        self.assertTrue(status["sources"]["legacy"]["live"])
        self.assertEqual(status["sources"]["legacy"]["interval_seconds"], 10)

    def test_a_numeric_snapshot_interval_remains_supported(self):
        from campus_pu.api.app import _live_status

        now = 1000.0
        status = _live_status(
            {"interval": 5, "sources": {"sims": {"read_at": now - 20}}},
            10,
            now,
        )

        self.assertFalse(status["sources"]["sims"]["live"])
        self.assertEqual(status["interval"], 5)


class TestPortResolution(unittest.TestCase):
    """A busy port must not kill the service with a traceback.

    Double-clicking the launcher twice is an ordinary thing to do, and
    the second click used to end in "only one usage of each socket
    address is normally permitted" and a dead console.
    """

    def test_a_free_port_is_used(self):
        from campus_pu.cli import _port_is_free, _resolve_port

        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            probe.bind(("127.0.0.1", 0))
            free_port = probe.getsockname()[1]

        # Ask for a port that is certainly free.
        port, already = _resolve_port("127.0.0.1", free_port)

        self.assertEqual(port, free_port)
        self.assertFalse(already)

    def test_a_busy_port_moves_to_the_next_free_one(self):
        from campus_pu.cli import _resolve_port

        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as taken:
            taken.bind(("127.0.0.1", 0))
            taken.listen(1)
            busy = taken.getsockname()[1]

            port, already = _resolve_port("127.0.0.1", busy)

            self.assertFalse(already, "a foreign service is not CAMPUS.PU")
            self.assertGreater(port, busy)

    def test_an_already_running_campus_is_reused(self):
        from campus_pu.cli import _resolve_port

        from campus_pu.api.app import create_app

        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        probe.close()

        # A real CAMPUS.PU service on that port.
        import uvicorn
        import threading

        settings = Settings.from_env()
        settings.embedding_backend = "hash"
        app = create_app(settings)
        config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error")
        server = uvicorn.Server(config)
        thread = threading.Thread(target=server.run, daemon=True)
        thread.start()
        try:
            import time

            deadline = time.monotonic() + 30.0
            while not server.started and time.monotonic() < deadline:
                time.sleep(0.1)
            self.assertTrue(server.started, "CAMPUS.PU did not finish starting")

            resolved, already = _resolve_port("127.0.0.1", port)

            self.assertTrue(already)
            self.assertEqual(resolved, port)
        finally:
            server.should_exit = True
            thread.join(timeout=5)


if __name__ == "__main__":
    unittest.main()
