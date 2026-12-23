"""What PUPA knows about the student, and what she does about it.

These are the tests for the surface the student touches: the profile of
the student herself, the reminders, the triage of what matters, the
surprise, and the panel that holds them all.

The chat path is tested too, because "remember my name is Rasel" and
"remind me to submit the assignment at 5pm" are sentences a student
types, not API calls, and a feature that only works when called by
hand is not a feature.
"""

from __future__ import annotations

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
class TestTheStudentsOwnRecord(unittest.TestCase):
    def setUp(self):
        self._tmp = TemporaryDirectory(ignore_cleanup_errors=True)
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
        try:
            self.client.close()
        except Exception:  # noqa: BLE001 - the cleanup must still happen
            pass
        self._tmp.cleanup()

    def _sign_up(self):
        response = self.client.post(
            "/signup",
            json={
                "name": "Own Record",
                "email": "own-record@pu.edu.bd",
                "password": "hunter2hunter2",
            },
        )
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def _chat(self, question):
        """Ask a question and return the answer text.

        The stream is server-sent events: the name of the event is on
        its own line, and the answer is in the payload of the "done"
        event.
        """

        import json

        text = ""
        with self.client.stream(
            "POST", "/chat", json={"question": question, "session_id": "default"}
        ) as response:
            event = ""
            for line in response.iter_lines():
                if line.startswith("event: "):
                    event = line[7:].strip()
                elif line.startswith("data: "):
                    payload = json.loads(line[6:])
                    if event == "done":
                        text = payload["answer"].get("answer", "")
        return text

    # -- the profile ------------------------------------------------------

    def test_signed_out_there_is_no_profile(self):
        response = self.client.get("/api/profile")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["signed_out"])

    def test_a_fact_is_kept(self):
        self._sign_up()
        response = self.client.post("/api/profile", json={"fact": "my name is Rasel"})
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["key"], "name")
        self.assertEqual(response.json()["value"], "Rasel")

    def test_the_fact_is_read_back(self):
        self._sign_up()
        self.client.post("/api/profile", json={"fact": "my name is Rasel"})
        response = self.client.get("/api/profile")
        facts = response.json()["facts"]
        self.assertEqual(len(facts), 1)
        self.assertEqual(facts[0]["value"], "Rasel")

    def test_a_fact_can_be_forgotten(self):
        self._sign_up()
        self.client.post("/api/profile", json={"fact": "my name is Rasel"})
        response = self.client.delete("/api/profile", params={"key": "name"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["facts"], [])

    def test_a_line_with_no_fact_in_it_is_refused(self):
        self._sign_up()
        response = self.client.post("/api/profile", json={"fact": "remember that"})
        self.assertEqual(response.status_code, 400)

    def test_a_word_is_not_a_fact(self):
        """A lesson about a word belongs to the talking memory."""

        self._sign_up()
        response = self.client.post(
            "/api/profile", json={"fact": "hw means homework"}
        )
        self.assertEqual(response.status_code, 400)

    # -- the reminders ----------------------------------------------------

    def test_signed_out_there_are_no_reminders(self):
        response = self.client.get("/api/reminders")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["signed_out"])

    def test_a_reminder_is_set(self):
        self._sign_up()
        response = self.client.post(
            "/api/reminders",
            json={"text": "submit the ENG 105 assignment", "when": "tomorrow at 11"},
        )
        self.assertEqual(response.status_code, 200, response.text)
        reminder = response.json()["reminder"]
        self.assertEqual(reminder["text"], "submit the ENG 105 assignment")
        self.assertGreater(reminder["at"], 0)

    def test_a_reminder_with_no_time_is_refused(self):
        self._sign_up()
        response = self.client.post(
            "/api/reminders", json={"text": "submit the assignment", "when": "soon"}
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("when", response.json()["detail"].lower())

    def test_a_reminder_can_be_taken_back(self):
        self._sign_up()
        created = self.client.post(
            "/api/reminders", json={"text": "call home", "when": "in 2 hours"}
        ).json()
        identifier = created["reminder"]["id"]
        response = self.client.delete(f"/api/reminders/{identifier}")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["removed"])
        self.assertEqual(self.client.get("/api/reminders").json()["reminders"], [])

    def test_the_reminders_are_listed(self):
        self._sign_up()
        self.client.post(
            "/api/reminders", json={"text": "call home", "when": "in 2 hours"}
        )
        reminders = self.client.get("/api/reminders").json()["reminders"]
        self.assertEqual(len(reminders), 1)

    # -- the surprise -----------------------------------------------------

    def test_a_surprise_is_offered(self):
        self._sign_up()
        response = self.client.get("/api/pupa/surprise")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data["available"])
        self.assertTrue(data["surprise"]["art"])
        self.assertIn("why", data["surprise"])

    def test_the_surprise_is_a_fresh_one_when_asked(self):
        self._sign_up()
        first = self.client.get("/api/pupa/surprise").json()
        second = self.client.get("/api/pupa/surprise", params={"fresh": 1}).json()
        self.assertTrue(first["available"])
        self.assertTrue(second["available"])

    def test_the_surprise_comes_once_a_day(self):
        self._sign_up()
        self.client.get("/api/pupa/surprise")
        again = self.client.get("/api/pupa/surprise").json()
        self.assertFalse(again["available"])

    def test_signed_out_there_is_no_surprise(self):
        response = self.client.get("/api/pupa/surprise")
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()["available"])

    # -- the panel --------------------------------------------------------

    def test_the_panel_holds_everything(self):
        self._sign_up()
        self.client.post("/api/profile", json={"fact": "my name is Rasel"})
        self.client.post(
            "/api/reminders", json={"text": "call home", "when": "in 2 hours"}
        )
        response = self.client.get("/api/pupa/panel")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(len(data["profile"]), 1)
        self.assertEqual(len(data["reminders"]), 1)
        self.assertIn("important", data)
        self.assertIn("chats", data)
        self.assertIn("your name is Rasel", data["description"])

    def test_signed_out_the_panel_is_empty(self):
        response = self.client.get("/api/pupa/panel")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["signed_out"])

    # -- the things worth knowing about -----------------------------------

    def test_the_important_things_are_listed(self):
        self._sign_up()
        response = self.client.get("/api/important")
        self.assertEqual(response.status_code, 200)
        self.assertIn("items", response.json())

    def test_the_commands_are_there(self):
        response = self.client.get("/api/commands")
        names = [command["name"] for command in response.json()["commands"]]
        self.assertIn("profile", names)
        self.assertIn("reminders", names)
        self.assertIn("important", names)
        self.assertIn("chats", names)

    # -- the sentences a student types -------------------------------------

    def test_the_student_can_teach_a_fact(self):
        self._sign_up()
        answer = self._chat("remember my name is Rasel")
        self.assertIn("Rasel", answer)
        facts = self.client.get("/api/profile").json()["facts"]
        self.assertEqual(facts[0]["value"], "Rasel")

    def test_the_student_can_forget_a_fact(self):
        self._sign_up()
        self.client.post("/api/profile", json={"fact": "my name is Rasel"})
        answer = self._chat("forget my name")
        self.assertIn("forgotten", answer.lower())

    def test_the_student_can_ask_for_a_reminder(self):
        self._sign_up()
        answer = self._chat("remind me to submit the ENG 105 assignment at 5pm")
        self.assertIn("remind", answer.lower())
        reminders = self.client.get("/api/reminders").json()["reminders"]
        self.assertEqual(len(reminders), 1)
        self.assertEqual(reminders[0]["text"], "submit the ENG 105 assignment")

    def test_a_reminder_with_no_time_asks_for_one(self):
        self._sign_up()
        answer = self._chat("remind me to submit the ENG 105 assignment")
        self.assertIn("when", answer.lower())
        self.assertEqual(self.client.get("/api/reminders").json()["reminders"], [])

    def test_the_student_can_ask_for_a_surprise(self):
        self._sign_up()
        answer = self._chat("surprise me")
        self.assertTrue(answer.strip())


if __name__ == "__main__":
    unittest.main()
