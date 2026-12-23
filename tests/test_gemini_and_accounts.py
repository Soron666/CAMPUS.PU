"""Tests for the changes made on 22 November 2026.

Five things changed, and each of them has a test here that would fail
without the change:

1. **Gemini only.**  There is no local model any more.  The provider is
   Gemini when a key is configured and the offline stub when it is not,
   and nothing asks a local server for an answer.
2. **Answers that are shaped for the question.**  A fee schedule is a
   table and a procedure is numbered steps, and the instructions say so.
3. **A light/dark switch.**  The choice is remembered, and the page is
   painted in that theme before the first pixel.
4. **Chats that belong to the account.**  A signed-in student's chats
   survive a restart of the service, and one of them -- or all of them
   -- can be deleted for good.
5. **A record that is fetched correctly and regularly.**  SIMS,
   Classroom and Calendar are re-read on a schedule, a WhatsApp message
   is filed under the account it belongs to, and a source that fails is
   named rather than silently dropped.
"""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from campus_pu.config import Settings


class GeminiOnlyTest(unittest.TestCase):
    """There is no local model any more."""

    def test_auto_chooses_gemini_when_there_is_a_key(self):
        from campus_pu.llm.provider import build_provider

        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": "a-key"}, clear=False):
            provider = build_provider(Settings.from_env(llm_provider="auto"))
        self.assertEqual(provider.name, "gemini")

    def test_auto_falls_back_to_the_offline_stub_without_a_key(self):
        from campus_pu.llm.provider import build_provider

        env = {k: v for k, v in os.environ.items() if "GEMINI" not in k.upper()}
        with mock.patch.dict(os.environ, env, clear=True):
            provider = build_provider(Settings.from_env(llm_provider="auto"))
        self.assertEqual(provider.name, "extractive")

    def test_there_is_no_ollama_setting_left(self):
        settings = Settings.from_env()
        self.assertFalse(
            [name for name in vars(settings) if "ollama" in name.lower()],
            "the local model is gone; its settings are gone with it",
        )

    def test_the_embedding_backends_are_fastembed_and_hash(self):
        from campus_pu.retrieval.dense import build_backend

        settings = Settings.from_env(embedding_backend="hash")
        backend = build_backend(settings)
        self.assertIn(backend.name, {"fastembed", "hash"})

    def test_the_shipped_model_is_a_gemini_model(self):
        from campus_pu.llm.http_providers import resolve_gemini_model

        self.assertTrue(resolve_gemini_model("").startswith("gemini-"))


class AnswerShapeTest(unittest.TestCase):
    """The answer is shaped to fit the question."""

    def test_the_prompt_asks_for_a_table_when_the_source_has_rows(self):
        from campus_pu.llm.prompts import SYSTEM_PROMPT

        self.assertIn("table", SYSTEM_PROMPT.lower())

    def test_the_prompt_asks_for_numbered_steps_for_a_procedure(self):
        from campus_pu.llm.prompts import SYSTEM_PROMPT

        self.assertIn("numbered steps", SYSTEM_PROMPT.lower())

    def test_the_grounded_prompt_carries_the_same_instructions(self):
        from campus_pu.llm.prompts import build_grounded_prompt

        prompt = build_grounded_prompt(
            "What is the tuition fee?", [("S1", "Per Credit Fee (BDT): 500")]
        )
        self.assertIn("markdown table", prompt.lower())
        self.assertIn("numbered steps", prompt.lower())

    def test_the_refusal_rule_is_still_there(self):
        from campus_pu.llm.prompts import SYSTEM_PROMPT

        self.assertIn("I could not find that", SYSTEM_PROMPT)

    def test_a_citation_is_still_required(self):
        from campus_pu.llm.prompts import SYSTEM_PROMPT

        self.assertIn("[S1]", SYSTEM_PROMPT)


class ConversationStoreTest(unittest.TestCase):
    """A chat belongs to the account that made it."""

    def setUp(self):
        os.environ["CAMPUS_PU_EMBEDDING_BACKEND"] = "hash"
        os.environ["CAMPUS_PU_LLM_PROVIDER"] = "extractive"
        os.environ["CAMPUS_PU_WARMUP"] = "0"
        # The refresher goes through the network, and a test is not the
        # place for that.
        os.environ["CAMPUS_PU_CONNECTOR_REFRESH_ENABLED"] = "0"

    def tearDown(self):
        # The settings are read from the environment, so a value left
        # behind here would decide what the next test does.
        for name in (
            "CAMPUS_PU_EMBEDDING_BACKEND",
            "CAMPUS_PU_LLM_PROVIDER",
            "CAMPUS_PU_WARMUP",
            "CAMPUS_PU_CONNECTOR_REFRESH_ENABLED",
        ):
            os.environ.pop(name, None)

    def _client(self, tmp: str):
        """A client over a scratch account database.

        The corpus and the index stay where they are -- the questions
        are real questions about the real documents -- but the accounts
        are the test's own, so a test cannot touch a student's account
        and two tests cannot see each other's.
        """

        from fastapi.testclient import TestClient

        from campus_pu.api.app import create_app

        data = Path(tmp) / "data"
        settings = Settings.from_env(
            accounts_db=data / "accounts.db",
            accounts_key=data / "master.key",
        )
        # The client is used as a context manager so that the service's
        # shutdown runs and the account database is closed with it.  On
        # Windows an open database file cannot be deleted, and the
        # scratch directory could not be cleaned up afterwards.
        return TestClient(create_app(settings), base_url="http://localhost")

    def test_a_signed_in_students_chats_survive_a_restart_of_the_service(self):
        """The chat is on disk, not only in the service's memory."""

        with tempfile.TemporaryDirectory() as tmp:
            with self._client(tmp) as client:
                client.post(
                    "/signup",
                    json={"name": "A", "email": "a@example.com", "password": "correct horse 1"},
                )
                client.post(
                    "/chat",
                    json={"question": "What is the credit distribution?", "session_id": "one"},
                )
                listing = client.get("/chat/conversations")
                self.assertEqual(listing.status_code, 200)
                chats = listing.json()["conversations"]
                self.assertEqual(len(chats), 1, "the chat should be in the account")
                self.assertEqual(chats[0]["id"], "one")

            # A second service over the same data directory, and a fresh
            # browser: the student signs in again, and the chat is
            # still there, because it was written to the account.
            with self._client(tmp) as again:
                again.post(
                    "/login",
                    json={"email": "a@example.com", "password": "correct horse 1"},
                )
                chats = again.get("/chat/conversations").json()["conversations"]
                self.assertEqual(len(chats), 1, "the chat should survive a restart")
                self.assertIn("credit", chats[0]["title"].lower())

    def test_a_chat_can_be_deleted_and_stays_deleted(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self._client(tmp) as client:
                client.post(
                    "/signup",
                    json={"name": "A", "email": "a@example.com", "password": "correct horse 1"},
                )
                client.post("/chat", json={"question": "Fees?", "session_id": "one"})
                deleted = client.delete("/chat/conversations/one")
                self.assertEqual(deleted.status_code, 200)
                self.assertTrue(deleted.json()["deleted"])
                self.assertEqual(client.get("/chat/conversations").json()["conversations"], [])

    def test_all_the_chats_can_be_deleted_at_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self._client(tmp) as client:
                client.post(
                    "/signup",
                    json={"name": "A", "email": "a@example.com", "password": "correct horse 1"},
                )
                client.post("/chat", json={"question": "Fees?", "session_id": "one"})
                client.post("/chat", json={"question": "Hostels?", "session_id": "two"})
                self.assertEqual(len(client.get("/chat/conversations").json()["conversations"]), 2)
                cleared = client.delete("/chat/conversations")
                self.assertEqual(cleared.status_code, 200)
                self.assertEqual(cleared.json()["deleted"], 2)
                self.assertEqual(client.get("/chat/conversations").json()["conversations"], [])

    def test_one_student_cannot_see_another_students_chats(self):
        """The scoping rule, with the chat list this time."""

        with tempfile.TemporaryDirectory() as tmp:
            with self._client(tmp) as client:
                client.post(
                    "/signup",
                    json={"name": "A", "email": "a@example.com", "password": "correct horse 1"},
                )
                client.post("/chat", json={"question": "My fees?", "session_id": "mine"})
                self.assertEqual(len(client.get("/chat/conversations").json()["conversations"]), 1)

            # A second student on the same machine, in their own browser.
            with self._client(tmp) as other:
                other.post(
                    "/signup",
                    json={"name": "B", "email": "b@example.com", "password": "correct horse 2"},
                )
                self.assertEqual(
                    other.get("/chat/conversations").json()["conversations"],
                    [],
                    "the second student's account must not show the first student's chats",
                )

    def test_signed_out_there_is_no_chat_list(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self._client(tmp) as client:
                listing = client.get("/chat/conversations")
                self.assertEqual(listing.status_code, 200)
                self.assertEqual(listing.json()["conversations"], [])


class RefresherTest(unittest.TestCase):
    """The student's own record is fetched correctly and regularly."""

    class FakeUser:
        """A student, with the one thing the refresher needs of one."""

        def __init__(self, user_id: int = 1) -> None:
            self.id = user_id
            self.email = "student@example.com"

    def test_a_sims_read_that_found_nothing_is_not_stored_as_the_record(self):
        """An empty read must not look like a student with no results."""

        from campus_pu.refresh import Refresher

        class FakeStore:
            def __init__(self):
                self.records = {}

            def connector_for(self, user, name):
                return {"secret": "pw", "account": "u"} if name == "sims" else None

            def set_record(self, user, key, payload):
                self.records[key] = payload

            def get_record(self, user, key):
                return self.records.get(key)

            def list_users(self):
                return []

            def connector_names(self, user):
                return []

        store = FakeStore()

        class FakeResolver:
            def fetch_sims(self, credentials):
                return {"facts": [], "errors": ["no record here"], "links": []}

        refresher = Refresher(store_factory=lambda: store, resolver_factory=lambda u: FakeResolver())
        report = refresher.refresh_user(self.FakeUser())
        self.assertNotIn("sims", store.records, "an empty read must not become the record")
        self.assertIn("sims", report["errors"])

    def test_a_sims_read_that_found_facts_is_stored(self):
        from campus_pu.refresh import Refresher

        class FakeStore:
            def __init__(self):
                self.records = {}

            def connector_for(self, user, name):
                return {"secret": "pw", "account": "u"} if name == "sims" else None

            def set_record(self, user, key, payload):
                self.records[key] = payload

            def get_record(self, user, key):
                return self.records.get(key)

            def list_users(self):
                return []

            def connector_names(self, user):
                return []

        store = FakeStore()

        class FakeResolver:
            def fetch_sims(self, credentials):
                return {"facts": [{"label": "CGPA", "value": "3.7"}]}

        refresher = Refresher(store_factory=lambda: store, resolver_factory=lambda u: FakeResolver())
        refresher.refresh_user(self.FakeUser())
        self.assertIn("sims", store.records)

    def test_a_whatsapp_message_is_filed_under_the_account_it_belongs_to(self):
        """A message that belongs to nobody is not shown to anybody."""

        from campus_pu.refresh import Refresher

        class FakeStore:
            def __init__(self):
                self.records = {}

            def set_record(self, user, key, payload):
                self.records.setdefault(user, {})[key] = payload

            def get_record(self, user, key):
                return self.records.get(user, {}).get(key)

            def connector_for(self, user, name):
                return None

            def list_users(self):
                return []

            def connector_names(self, user):
                return []

        store = FakeStore()
        refresher = Refresher(store_factory=lambda: store, resolver_factory=lambda u: None)
        refresher.store_whatsapp_message("student-1", {"text": "the exam is on Friday"})
        self.assertEqual(
            len(refresher.whatsapp_messages("student-1")),
            1,
            "the message must be kept with the student's own record",
        )
        self.assertEqual(
            refresher.whatsapp_messages("student-2"),
            [],
            "another student must not see it",
        )

    def test_the_webhook_message_carries_the_number_id_it_arrived_on(self):
        from campus_pu.refresh import parse_webhook_messages

        payload = {
            "entry": [
                {
                    "id": "1234567",
                    "changes": [
                        {
                            "value": {
                                "messages": [
                                    {
                                        "from": "8801700000000",
                                        "timestamp": "1700000000",
                                        "text": {"body": "the schedule changed"},
                                    }
                                ]
                            }
                        }
                    ],
                }
            ]
        }
        messages = parse_webhook_messages(payload)
        self.assertEqual(len(messages), 1)
        number_id, message = messages[0]
        self.assertEqual(number_id, "1234567")
        self.assertEqual(message["text"], "the schedule changed")

    def test_the_refresh_interval_is_a_setting(self):
        settings = Settings.from_env()
        self.assertGreater(settings.connector_refresh_seconds, 0)


class ThemeTest(unittest.TestCase):
    """The light/dark switch, on the page and in the file."""

    def test_the_page_settles_the_theme_before_the_first_paint(self):
        web = Path(__file__).resolve().parent.parent / "campus_pu" / "api" / "web"
        html = (web / "index.html").read_text(encoding="utf-8")
        self.assertIn("campuspu.theme", html)
        self.assertIn("data-theme", html)

    def test_the_switch_is_in_the_top_bar(self):
        web = Path(__file__).resolve().parent.parent / "campus_pu" / "api" / "web"
        html = (web / "index.html").read_text(encoding="utf-8")
        self.assertIn('id="themeBtn"', html)

    def test_both_palettes_are_reachable(self):
        """Dark, whether the system says so or the student asks for it."""

        web = Path(__file__).resolve().parent.parent / "campus_pu" / "api" / "web"
        css = (web / "styles.css").read_text(encoding="utf-8")
        self.assertIn('html[data-theme="dark"]', css)
        self.assertIn("prefers-color-scheme: dark", css)
        # An explicit light choice has to win over a dark system.
        self.assertIn('html:not([data-theme="light"])', css)


class MarkdownTableTest(unittest.TestCase):
    """A table in an answer is a table, not a paragraph of pipes."""

    def _render(self, source: str) -> str:
        """Run the page's own markdown renderer over some text.

        The renderer is read out of ``app.js`` rather than copied, so
        the test fails when the page's behaviour changes and not only
        when this file changes.
        """

        import re
        import shutil
        import subprocess
        import sys

        # **The renderer is run by node, and a machine may not have it.**
        # The suite's other renderer tests skip when node is not on the
        # machine; this one ran node unconditionally and failed on a
        # machine without it -- so one test passed only on the machine
        # that had node installed.  The skip is the same one the other
        # renderer tests use.
        if not shutil.which("node"):
            self.skipTest("node is not on this machine")

        web = Path(__file__).resolve().parent.parent / "campus_pu" / "api" / "web"
        script = web / "_render_check.js"
        script.write_text(
            "const fs=require('fs');\n"
            "const src=fs.readFileSync(process.argv[2],'utf8');\n"
            "function grab(name){const s=src.indexOf('function '+name+'(');"
            "if(s<0)throw new Error(name);let d=0,i=src.indexOf('{',s);"
            "for(;i<src.length;i++){if(src[i]==='{')d++;else if(src[i]==='}'){d--;if(!d)break;}}"
            "return src.slice(s,i+1);}\n"
            "const code=['escapeHtml','inline','isSeparator','splitRow','alignments',"
            "'cellStyle','renderTable','renderMarkdown'].map(grab).join('\\n');\n"
            "const fn=new Function(code+';return renderMarkdown;');\n"
            "process.stdout.write(fn()(process.argv[3]||''));\n",
            encoding="utf-8",
        )
        try:
            result = subprocess.run(
                [sys.executable and "node", str(script), str(web / "app.js"), source],
                capture_output=True,
                text=True,
                timeout=60,
            )
        finally:
            script.unlink(missing_ok=True)
        if result.returncode != 0:
            self.fail("the renderer could not be run: " + result.stderr[:400])
        return result.stdout

    def test_a_pipe_table_becomes_a_table(self):
        html = self._render("| Item | Fee |\n|---|---:|\n| Per credit | 500 |")
        self.assertIn("<table", html)
        self.assertIn("<th", html)

    def test_a_sentence_with_a_pipe_stays_a_sentence(self):
        html = self._render("The fee is 500 | 600 BDT in total.")
        self.assertNotIn("<table", html)
        self.assertIn("<p>", html)

    def test_the_renderer_still_refuses_to_run_model_html(self):
        html = self._render("**<script>alert(1)</script>**")
        self.assertNotIn("<script>", html)
        self.assertIn("&lt;script&gt;", html)


if __name__ == "__main__":
    unittest.main()
