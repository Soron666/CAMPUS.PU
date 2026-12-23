"""Regression tests for the four problems reported in November 2026.

1. SIMS showed "connected" but no record was ever read.
2. A taught PDF was reported as saved but the assistant never found it.
3. Old chats could not be deleted.
4. The Google Gemini API could not stand in for the local model.
"""

from __future__ import annotations

import http.server
import json
import os
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from campus_pu.integrations.sims import SimsSession

LOGIN_FORM = (
    '<html><body><a href="/students">Student Section</a>'
    '<form><input name="data[User][username]">'
    '<input name="data[User][password]"></form></body></html>'
)
HOME = '<html><body><a href="/users/logout">Logout</a><a href="/students">Student Section</a></body></html>'
ATTENDANCE = (
    "<html><body><a href='/users/logout'>Logout</a>"
    "<table><tr><th>Course</th><th>Attendance</th></tr>"
    "<tr><td>CSE 322</td><td>87%</td></tr></table></body></html>"
)


class FakeSims(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):  # silence
        pass

    def _send(self, body, status=200, cookie=None):
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        if cookie:
            self.send_header("Set-Cookie", cookie)
        self.end_headers()
        self.wfile.write(body.encode())

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        self.rfile.read(length)
        self._send(HOME, cookie="sid=ok; Path=/")

    def do_GET(self):
        signed_in = "sid=ok" in (self.headers.get("Cookie") or "")
        if not signed_in:
            return self._send(LOGIN_FORM)
        if self.path == "/students/attendance":
            return self._send(ATTENDANCE)
        self._send("", status=404)


class SimsReadTest(unittest.TestCase):
    def test_a_signed_in_session_actually_returns_facts(self):
        server = http.server.HTTPServer(("127.0.0.1", 0), FakeSims)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            session = SimsSession(
                username="u", base_url=f"http://127.0.0.1:{server.server_port}"
            )
            session.login("pw")
            facts = session.read({"attendance": "/students/attendance"})
        finally:
            server.shutdown()
        self.assertTrue(facts, "a working session must yield facts, not 'not accepted'")
        self.assertTrue(any("87%" in fact.label + fact.value for fact in facts))
        self.assertEqual(session.page_errors(), [])

    def test_login_form_is_still_refused(self):
        self.assertTrue(SimsSession._is_login_page(LOGIN_FORM))
        self.assertFalse(SimsSession._is_login_page(ATTENDANCE))


class SimsMenuDiscoveryTest(unittest.TestCase):
    """The real SIMS menu is followed; a 'not found' page is never a fact."""

    def test_menu_links_are_used_and_not_found_pages_are_errors(self):
        menu = (
            '<a href="/users/logout">Logout</a>'
            '<a href="/studentarea/result_view">My Result</a>'
            '<a href="/studentarea/dues">Fees &amp; Payments</a>'
        )

        class Handler(FakeSims):
            def do_POST(self):
                length = int(self.headers.get("Content-Length", 0))
                self.rfile.read(length)
                self._send("<html><body>" + menu + "</body></html>", cookie="sid=ok; Path=/")

            def do_GET(self):
                if "sid=ok" not in (self.headers.get("Cookie") or ""):
                    return self._send(LOGIN_FORM)
                if self.path == "/studentarea/result_view":
                    return self._send(
                        "<table><tr><th>Course</th><th>Grade</th></tr>"
                        "<tr><td>CSE 101</td><td>A</td></tr></table>"
                    )
                # SIMS answers a missing page with 200 and this text
                self._send("<h1>The requested address was not found on this server.</h1>")

        server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            session = SimsSession(
                username="u", base_url=f"http://127.0.0.1:{server.server_port}"
            )
            session.login("pw")
            facts = session.read()
        finally:
            server.shutdown()
        text = " ".join(f.label + f.value for f in facts)
        self.assertIn("CSE 101", text)
        self.assertNotIn("not found", text.lower())
        errors = " ".join(session.page_errors())
        self.assertIn("no page at this address", errors)  # e.g. attendance
        self.assertTrue(any("My Result" in link for link in session.links))


class PersonalRoutingTest(unittest.TestCase):
    def test_registered_courses_and_followups_reach_sims(self):
        from campus_pu.personal import detect_topics, _is_personal

        self.assertIn("courses", detect_topics("what are my register courses?"))
        self.assertTrue(_is_personal("what are my register courses?"))
        self.assertEqual(detect_topics("what are mine?"), [])

    def test_missing_section_is_reported_not_replaced_by_other_pages(self):
        from campus_pu.integrations.sims import Fact
        from campus_pu.personal import PersonalResolver

        class Store:
            def connector_for(self, user, name):
                return {"account": "u", "secret": "pw"}

            def get_record(self, user, name):
                return {}

            def set_record(self, user, name, payload):
                pass

        class User:
            email = "a@b.c"

        payload = {
            "facts": [Fact("fees", "Balance", "-6000").to_dict(),
                      Fact("schedule", "CSE403", "Friday").to_dict()],
            "pages": [{"key": "results", "path": "/x", "error": "SIMS has no page at this address"}],
            "links": ["Home -> /students"],
        }
        resolver = PersonalResolver(account_store=Store(), user=User(), fetch_sims=lambda c: dict(payload))
        ctx = resolver.collect("what are my results so far?")
        self.assertEqual(ctx.sources, [], "fees/schedule must not be offered as 'results'")
        self.assertTrue(any("results page" in n for n in ctx.notes))

        ctx = resolver.collect("what are mine?", history=["what are my results so far?"])
        self.assertEqual(ctx.topics, ["results"], "a follow-up keeps the earlier subject")

        ctx = resolver.collect("what are my register courses?")
        self.assertTrue(any("CSE403" in s.text for s in ctx.sources))

    def test_prompt_names_the_real_labels_when_personal_sources_exist(self):
        from campus_pu.llm.prompts import build_grounded_prompt

        with_personal = build_grounded_prompt("q", [("P1", "x"), ("S1", "y")])
        self.assertIn("such as [P1]", with_personal)
        plain = build_grounded_prompt("q", [("S1", "y")])
        self.assertIn("citing them as [S1], [S2] and so on", plain)


class ReindexRaceTest(unittest.TestCase):
    def test_a_document_saved_during_a_build_is_built_afterwards(self):
        from campus_pu import knowledge

        builds: list[int] = []
        release = threading.Event()

        def slow_build(settings):
            builds.append(1)
            if len(builds) == 1:
                release.wait(5)

        with mock.patch.object(knowledge, "rebuild_index", slow_build):
            knowledge._schedule_reindex(object())   # starts build 1
            knowledge._schedule_reindex(object())   # arrives during build 1
            release.set()
            self.assertTrue(knowledge.wait_for_reindex(10))
        self.assertEqual(len(builds), 2, "the second document needs its own build")


class ScannedPdfTest(unittest.TestCase):
    def test_a_pdf_with_no_text_is_refused_not_silently_dropped(self):
        from campus_pu.config import Settings
        from campus_pu.knowledge import add_upload

        blank = (
            b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n"
            b"2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n"
            b"3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 200 200]>>endobj\n"
            b"trailer<</Root 1 0 R/Size 4>>\n%%EOF"
        )
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            settings = Settings.from_env(root=root)
            pdf = root / "scan.pdf"
            pdf.write_bytes(blank)
            env = {k: v for k, v in os.environ.items() if "GEMINI" not in k}
            with mock.patch.dict(os.environ, env, clear=True), \
                 mock.patch(
                     "campus_pu.llm.http_providers.gemini_keys", return_value=[]
                 ):
                with self.assertRaises(ValueError) as caught:
                    add_upload(settings, pdf, filename="scan.pdf")
            self.assertIn("scanned PDF", str(caught.exception))


class DeleteChatTest(unittest.TestCase):
    def setUp(self):
        os.environ["CAMPUS_PU_EMBEDDING_BACKEND"] = "hash"
        os.environ["CAMPUS_PU_LLM_PROVIDER"] = "extractive"
        os.environ["CAMPUS_PU_WARMUP"] = "0"

    def test_each_chat_is_its_own_conversation_and_can_be_deleted(self):
        from fastapi.testclient import TestClient

        from campus_pu.api.app import create_app
        from campus_pu.config import Settings

        with tempfile.TemporaryDirectory() as tmp:
            settings = Settings.from_env(root=Path(tmp))
            app = create_app(settings)
            # The client is used as a context manager so that the
            # service's shutdown runs and the account database is closed
            # with it.  On Windows an open SQLite file cannot be
            # deleted, and the scratch directory could not be cleaned up
            # afterwards -- which looked like a failure of the test
            # rather than of the cleanup.
            with TestClient(app, base_url="http://localhost") as client:
                client.post(
                    "/signup",
                    json={"name": "A", "email": "a@example.com", "password": "correct horse 1"},
                )
                r1 = client.get("/chat/history", params={"session_id": "one"})
                self.assertEqual(r1.status_code, 200)
                deleted = client.delete("/chat/history", params={"session_id": "one"})
                self.assertEqual(deleted.status_code, 200)
                self.assertTrue(deleted.json()["deleted"])

    def test_two_chats_of_one_account_have_different_keys(self):
        from campus_pu.api.accounts import Accounts
        from campus_pu.config import Settings

        class U:
            id = 7

        acc = Accounts(Settings.from_env(root=Path(tempfile.mkdtemp())), {})
        self.assertNotEqual(
            acc.conversation_key(U(), "a"), acc.conversation_key(U(), "b")
        )
        self.assertTrue(acc.conversation_key(U(), "a").startswith("user-7"))


class GeminiTest(unittest.TestCase):
    def test_a_non_gemini_model_name_is_not_sent_to_google(self):
        from campus_pu.llm.http_providers import DEFAULT_GEMINI_MODEL, resolve_gemini_model

        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("CAMPUS_PU_GEMINI_MODEL", None)
            self.assertEqual(resolve_gemini_model("gemma3:1b"), DEFAULT_GEMINI_MODEL)
            self.assertEqual(resolve_gemini_model(""), DEFAULT_GEMINI_MODEL)
            self.assertEqual(resolve_gemini_model("gemini-2.5-pro"), "gemini-2.5-pro")

    def test_the_models_prefix_google_uses_is_removed(self):
        from campus_pu.llm.http_providers import resolve_gemini_model

        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("CAMPUS_PU_GEMINI_MODEL", None)
            self.assertEqual(resolve_gemini_model("models/gemini-2.5-pro"), "gemini-2.5-pro")

    def test_thinking_is_off_so_the_token_cap_is_not_eaten(self):
        from campus_pu.llm.http_providers import GeminiProvider

        # The 2.5 family thinks before it answers, and the thinking is
        # counted against the token cap, so the field is switched off for
        # those models.
        provider = GeminiProvider(model="gemini-2.5-flash", api_key="k")
        body = provider._body("q", "sys", 0.1, 400)
        self.assertEqual(body["generationConfig"]["thinkingConfig"], {"thinkingBudget": 0})
        self.assertEqual(body["systemInstruction"]["parts"][0]["text"], "sys")

    def test_the_thinking_field_is_not_sent_to_a_model_that_refuses_it(self):
        from campus_pu.llm.http_providers import GeminiProvider

        # The flash-lite models answer a request carrying thinkingConfig
        # with "invalid argument", so it is never sent to them.
        provider = GeminiProvider(model="gemini-flash-lite-latest", api_key="k")
        body = provider._payload("gemini-flash-lite-latest", "q", "sys", 0.1, 400)
        self.assertNotIn("thinkingConfig", body["generationConfig"])

    def test_streaming_yields_text_chunks(self):
        from campus_pu.llm.http_providers import GeminiProvider

        events = [
            b'data: {"candidates":[{"content":{"parts":[{"text":"Hel"}]}}]}\n',
            b"\n",
            b'data: {"candidates":[{"content":{"parts":[{"text":"lo"}]}}]}\n',
        ]

        class Resp:
            def __enter__(self):
                return iter(events)

            def __exit__(self, *a):
                return False

        with mock.patch("urllib.request.urlopen", return_value=Resp()):
            out = list(GeminiProvider(api_key="k").generate_stream("hi"))
        self.assertEqual("".join(out), "Hello")

    def test_factory_builds_gemini_from_the_key(self):
        from campus_pu.config import Settings
        from campus_pu.llm.http_providers import DEFAULT_GEMINI_MODEL
        from campus_pu.llm.provider import build_provider

        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": "abc"}):
            provider = build_provider(Settings.from_env(llm_provider="gemini"))
        self.assertEqual(provider.name, "gemini")
        self.assertEqual(provider.model, DEFAULT_GEMINI_MODEL)
        self.assertTrue(provider.available())


class PasteKeyInUiTest(unittest.TestCase):
    def test_a_pasted_key_is_checked_saved_encrypted_and_used(self):
        from fastapi.testclient import TestClient

        from campus_pu.api.app import create_app
        from campus_pu.config import Settings
        from campus_pu.llm.provider import LLMResult

        key = "AIzaSyTESTTESTTESTTESTTEST1234"
        os.environ["CAMPUS_PU_WARMUP"] = "0"
        with tempfile.TemporaryDirectory() as tmp:
            settings = Settings.from_env(root=Path(tmp), llm_provider="extractive")
            client = TestClient(create_app(settings), base_url="http://localhost")

            bad = LLMResult(ok=False, error="HTTP 400: API key not valid")
            good = LLMResult(ok=True, text="ok")
            with mock.patch("campus_pu.llm.http_providers.GeminiProvider.generate", return_value=bad):
                self.assertEqual(client.put("/settings/llm", json={"api_key": key}).status_code, 400)
            self.assertEqual(client.put("/settings/llm", json={"api_key": "short"}).status_code, 400)

            try:
                with mock.patch("campus_pu.llm.http_providers.GeminiProvider.generate", return_value=good):
                    r = client.put("/settings/llm", json={"api_key": key})
                self.assertEqual(r.status_code, 200)
                self.assertNotIn(key, r.text)
                self.assertEqual(settings.llm_provider, "gemini")
                stored = (Path(tmp) / "data" / "llm.json").read_text()
                self.assertNotIn(key, stored, "the key must be encrypted at rest")
                self.assertEqual(client.get("/health").json()["provider"], "gemini")
                # it survives a restart
                settings2 = Settings.from_env(root=Path(tmp), llm_provider="auto")
                create_app(settings2)
                self.assertEqual(settings2.llm_provider, "gemini")
                self.assertTrue(client.delete("/settings/llm").json()["removed"])
            finally:
                os.environ.pop("GEMINI_API_KEY", None)


if __name__ == "__main__":
    unittest.main()
