"""What the page is told, and when.

Two things are checked here:

  * **A lesson says that it was a lesson.**  The page draws PUPA's
    learning -- the sparkles, the wide eyes -- and it can only draw
    what it is told.  So the answer to a lesson carries **what was
    learnt**, and a line that is not a lesson carries nothing.

  * **A reminder about something the student already has** takes its
    time from the record's own due date, and a reminder about
    anything else is still refused.

The service is asked over HTTP, so nothing here is a guess about what
the service does.
"""

from __future__ import annotations

import datetime
import json
import pathlib
import unittest


def _events(body: str) -> list[dict]:
    """The events in a stream of server-sent events."""

    found = []
    for block in body.split("\n\n"):
        name = None
        data = []
        for line in block.splitlines():
            if line.startswith("event:"):
                name = line.split(":", 1)[1].strip()
            elif line.startswith("data:"):
                data.append(line.split(":", 1)[1].strip())
        if name and data:
            try:
                found.append({"name": name, "data": json.loads("\n".join(data))})
            except Exception:  # noqa: BLE001 - a block that is not json is not an event
                continue
    return found


class TestTheServiceSaysWhatWasLearnt(unittest.TestCase):
    """The service, over HTTP."""

    @classmethod
    def setUpClass(cls) -> None:
        from tempfile import TemporaryDirectory

        from fastapi.testclient import TestClient

        from campus_pu.api.app import create_app
        from campus_pu.config import Settings
        from campus_pu.corpus.pipeline import build_corpus

        cls._tmp = TemporaryDirectory(ignore_cleanup_errors=True)
        root = pathlib.Path(cls._tmp.name)
        corpus = root / "corpus"
        corpus.mkdir()
        (corpus / "note.txt").write_text("The library opens at nine.", encoding="utf-8")
        settings = Settings.from_env(root=root)
        settings.embedding_backend = "hash"
        settings.llm_provider = "extractive"
        build_corpus(settings)
        cls.client = TestClient(create_app(settings), base_url="http://localhost")
        # One account for the whole class: the tests ask the same
        # service about the same student, and a second account would
        # only test that two accounts can exist.
        response = cls.client.post(
            "/signup",
            json={
                "name": "Learner",
                "email": "learner@pu.edu.bd",
                "password": "hunter2hunter2",
            },
        )
        if response.status_code != 200:
            response = cls.client.post(
                "/login",
                json={"email": "learner@pu.edu.bd", "password": "hunter2hunter2"},
            )
        assert response.status_code == 200, response.text

    @classmethod
    def tearDownClass(cls) -> None:
        try:
            cls.client.close()
        except Exception:  # noqa: BLE001
            pass
        cls._tmp.cleanup()

    def _chat(self, line: str) -> list[dict]:
        response = self.client.post("/chat", json={"question": line})
        self.assertEqual(response.status_code, 200, response.text)
        return _events(response.text)

    def test_a_word_that_was_taught_is_announced_as_learnt(self):
        events = self._chat("remember that hw means homework")
        done = [item for item in events if item["name"] == "done"]
        self.assertTrue(done, events)
        learned = done[0]["data"].get("learned")
        self.assertIsNotNone(learned, done[0]["data"])
        self.assertEqual(learned["kind"], "word")
        self.assertEqual(learned["phrase"], "hw")
        self.assertEqual(learned["meaning"], "homework")

    def test_a_fact_that_was_taught_is_announced_as_learnt(self):
        events = self._chat("remember my name is Rasel")
        done = [item for item in events if item["name"] == "done"]
        learned = done[0]["data"].get("learned")
        self.assertIsNotNone(learned, done[0]["data"])
        self.assertEqual(learned["kind"], "fact")

    def test_an_ordinary_question_announces_nothing_learnt(self):
        events = self._chat("what time does the library open")
        done = [item for item in events if item["name"] == "done"]
        self.assertTrue(done, events)
        self.assertIsNone(done[0]["data"].get("learned"))


class TestTheReminderMoment(unittest.TestCase):
    """When a reminder about a deadline fires."""

    def test_it_is_the_morning_of_the_day_before(self):
        from campus_pu.reminders import moment_before

        due = datetime.date.today() + datetime.timedelta(days=3)
        moment = moment_before(due)
        self.assertIsNotNone(moment)
        self.assertEqual(moment.date(), due - datetime.timedelta(days=1))
        self.assertEqual(moment.hour, 9)

    def test_a_deadline_that_has_gone_by_has_no_moment(self):
        from campus_pu.reminders import moment_before

        self.assertIsNone(moment_before(datetime.date.today() - datetime.timedelta(days=1)))


if __name__ == "__main__":
    unittest.main()
