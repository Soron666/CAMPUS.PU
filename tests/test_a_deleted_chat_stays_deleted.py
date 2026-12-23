"""A chat that was deleted stays deleted.

One of the three end-to-end tests.  The first uploads a PDF and asks
about it; the third (in its own file) fakes a SIMS sign-in and asks
about the attendance; this one deletes a chat and reloads.

The faults it pins:

* the entry used to go from the sidebar before the server had said so,
  and a refused delete brought the chat back with nothing said;
* an answer that was still being written put the chat back;
* a chat made while signed out lived in the browser, and deleting it
  while signed in left the browser's copy alone -- so signing out
  brought it back, and the server had never heard of it.
"""

from __future__ import annotations

import threading
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

from campus_pu.config import Settings

try:
    from fastapi.testclient import TestClient

    HAS_CLIENT = True
except Exception:  # pragma: no cover - depends on the environment
    HAS_CLIENT = False


class _AnAssistantThatWaits:
    """An assistant whose answer does not arrive until it is let go.

    The point of the test is what happens to a chat *while* its answer
    is on the way, so the answer has to be able to wait: the answer is
    held at the door until the test opens it.
    """

    def __init__(self) -> None:
        self.started = threading.Event()
        self.release = threading.Event()

    def ask_stream(self, question, **_kwargs):
        self.started.set()
        self.release.wait(30)
        yield {"type": "meta", "sources": []}
        yield {
            "type": "done",
            "answer": {
                "answer": "The library opens at nine in the morning.",
                "refused": False,
                "sources": [],
            },
        }


@unittest.skipUnless(HAS_CLIENT, "fastapi test client is not available")
class TestADeletedChatStaysDeleted(unittest.TestCase):
    """Delete a chat, then reload, and it is gone."""

    def setUp(self) -> None:
        from campus_pu.corpus.pipeline import build_corpus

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
        self.email = "soron@student.presidency.edu.bd"
        self.client.post(
            "/signup",
            json={"name": "Soron", "email": self.email, "password": "hunter2hunter2"},
        )

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _ask(self, session_id: str, question: str) -> None:
        with self.client.stream(
            "POST",
            "/chat",
            json={"question": question, "session_id": session_id},
        ) as response:
            for _line in response.iter_lines():
                pass

    def _chats(self) -> list:
        response = self.client.get("/chat/conversations")
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()["conversations"]

    def test_a_chat_is_in_the_sidebar_after_it_was_asked(self):
        self._ask("one", "when does the library open?")
        chats = self._chats()
        self.assertEqual(len(chats), 1)
        self.assertEqual(chats[0]["id"], "one")

    def test_the_chat_is_gone_after_it_was_deleted(self):
        self._ask("one", "when does the library open?")
        response = self.client.delete("/chat/history?session_id=one")
        self.assertEqual(response.status_code, 200, response.text)
        self.assertTrue(response.json()["deleted"])
        self.assertEqual(self._chats(), [])

    def test_the_chat_is_gone_after_a_reload(self):
        """The reload is the point: the chat does not come back."""

        self._ask("one", "when does the library open?")
        self.client.delete("/chat/history?session_id=one")
        self.client.get("/")  # the reload
        self.assertEqual(self._chats(), [])

    def test_the_history_of_a_deleted_chat_is_empty(self):
        self._ask("one", "when does the library open?")
        self.client.delete("/chat/history?session_id=one")
        response = self.client.get("/chat/history?session_id=one")
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["turns"], [])

    def test_a_chat_that_was_never_asked_can_be_deleted(self):
        """A ghost in the browser: the server has never heard of it.

        A chat made while signed out lives in the browser, and the
        service has no such thing.  The delete has to succeed anyway --
        the browser's copy is cleaned by the interface, and the service
        says yes to a chat it does not have.
        """

        response = self.client.delete("/chat/history?session_id=never-asked")
        self.assertEqual(response.status_code, 200, response.text)
        self.assertTrue(response.json()["deleted"])

    def test_an_answer_that_is_on_its_way_does_not_put_the_chat_back(self):
        """The chat was deleted; the answer was already being written.

        This is the fault the browser cannot fix on its own: the answer
        was on its way when the student deleted the chat, and when it
        arrived it put the chat straight back into the list.  The
        service therefore asks, before it writes the chat back, whether
        the chat it is writing is still the one under that key.
        """

        assistant = _AnAssistantThatWaits()
        errors: list = []

        def stream() -> None:
            try:
                with self.client.stream(
                    "POST",
                    "/chat",
                    json={"question": "when does the library open?", "session_id": "one"},
                ) as response:
                    for _line in response.iter_lines():
                        pass
            except Exception as error:  # noqa: BLE001 - reported by the test
                errors.append(error)

        with mock.patch(
            "campus_pu.api.app.build_assistant", return_value=assistant
        ):
            worker = threading.Thread(target=stream)
            worker.start()
            self.assertTrue(
                assistant.started.wait(30), "the answer never started"
            )

            # The student deletes the chat while the answer is writing.
            response = self.client.delete("/chat/history?session_id=one")
            self.assertEqual(response.status_code, 200, response.text)

            # Now the answer arrives.
            assistant.release.set()
            worker.join(30)

        self.assertEqual(errors, [])
        self.assertFalse(worker.is_alive(), "the answer never finished")
        self.assertEqual(self._chats(), [])

    def test_the_chat_is_written_back_when_nothing_was_deleted(self):
        """The rule must not break the ordinary case.

        The same answer, with no delete in the middle, still leaves the
        chat in the list -- otherwise "a deleted chat stays deleted"
        would have been fixed by "no chat is ever kept".
        """

        assistant = _AnAssistantThatWaits()
        errors: list = []

        def stream() -> None:
            try:
                with self.client.stream(
                    "POST",
                    "/chat",
                    json={"question": "when does the library open?", "session_id": "one"},
                ) as response:
                    for _line in response.iter_lines():
                        pass
            except Exception as error:  # noqa: BLE001 - reported by the test
                errors.append(error)

        with mock.patch(
            "campus_pu.api.app.build_assistant", return_value=assistant
        ):
            worker = threading.Thread(target=stream)
            worker.start()
            self.assertTrue(
                assistant.started.wait(30), "the answer never started"
            )
            assistant.release.set()
            worker.join(30)

        self.assertEqual(errors, [])
        self.assertFalse(worker.is_alive(), "the answer never finished")
        chats = self._chats()
        self.assertEqual(len(chats), 1)
        self.assertEqual(chats[0]["id"], "one")


class TestTheStoreKnowsWhatItHolds(unittest.TestCase):
    """The rule the service asks before it writes a chat back."""

    def test_the_store_holds_the_conversation_it_is_given(self):
        from campus_pu.conversation import ConversationStore

        store = ConversationStore()
        conversation = store.get("one")
        self.assertTrue(store.holds("one", conversation))

    def test_the_store_does_not_hold_a_chat_that_was_deleted(self):
        from campus_pu.conversation import ConversationStore

        store = ConversationStore()
        conversation = store.get("one")
        store.reset("one")
        self.assertFalse(store.holds("one", conversation))

    def test_the_store_does_not_hold_a_chat_that_was_replaced(self):
        from campus_pu.conversation import ConversationStore

        store = ConversationStore()
        conversation = store.get("one")
        store.reset("one")
        other = store.get("one")
        self.assertFalse(store.holds("one", conversation))
        self.assertTrue(store.holds("one", other))


if __name__ == "__main__":
    unittest.main()
