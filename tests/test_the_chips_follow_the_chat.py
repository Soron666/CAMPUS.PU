"""The chips follow the chat, and no chip is cut in half.

The student asked for two things about the row of chips under the box:

* **the text is being cut** -- the row scrolled sideways, the scrollbar
  was hidden, and nine of the seventeen commands were simply not there;
  the chip at the edge was cut in half;
* **the tags should follow the current chat** -- the questions that come
  next are about the answer that has just been given, and a row of chips
  that never changes as the chat goes on is a row of chips the student
  stops reading;
* **"this look ugly make it single line but auto update and slideable"**
  -- the row was made to wrap, and four lines of chips above the chat box
  looked like a wall.

So the row is **one line that slides sideways** -- the edge of the row
fades when there is more of the row that way, and the wheel slides it --
and the chips are asked for **with the chat**.

Run:
    python run_tests.py
"""

from __future__ import annotations

import unittest
from pathlib import Path

from campus_pu import tailor

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "campus_pu" / "api" / "web"


class _StubModel:
    """A model that writes down the prompt it was given."""

    def __init__(self):
        self.prompts: list[str] = []
        self.timeout = 0

    def generate(self, prompt, system=None, temperature=0.0, max_tokens=0):
        self.prompts.append(prompt)
        return type(
            "Answer",
            (),
            {"ok": True, "text": "The next step | What comes next for me? | why"},
        )()


class TestTheChipsFollowTheConversation(unittest.TestCase):
    """The model is told what the chat is about."""

    def setUp(self):
        tailor.forget()
        self.model = _StubModel()

    def tearDown(self):
        tailor.forget()

    def test_the_conversation_is_given_to_the_model(self):
        tailor.the_chips(
            self.model,
            "Course: CSE437-19",
            conversation="CONVERSATION SO FAR:\nstudent: when is the exam?\nEND CONVERSATION",
        )
        self.assertTrue(self.model.prompts)
        self.assertIn("when is the exam?", self.model.prompts[0])

    def test_without_a_conversation_the_prompt_is_as_it_was(self):
        tailor.the_chips(self.model, "Course: CSE437-19")
        self.assertNotIn("CONVERSATION SO FAR", self.model.prompts[0])

    def test_a_new_turn_gives_new_chips(self):
        """The chips are held under a key that carries the conversation, so
        the chips of the turn before are not the chips of this one."""

        first = tailor.the_chips(self.model, "Course: CSE437-19", conversation="student: a")
        second = tailor.the_chips(
            self.model, "Course: CSE437-19", conversation="student: a different question"
        )
        self.assertTrue(first)
        self.assertTrue(second)
        # Two conversations, two calls to the model: the second one was
        # not answered out of the first one's place.
        self.assertEqual(len(self.model.prompts), 2)
        self.assertIn("student: a different question", self.model.prompts[1])

    def test_the_same_conversation_is_answered_out_of_the_hold(self):
        tailor.the_chips(self.model, "Course: CSE437-19", conversation="student: a")
        tailor.the_chips(self.model, "Course: CSE437-19", conversation="student: a")
        self.assertEqual(len(self.model.prompts), 1)

    def test_the_chips_are_told_to_follow_the_chat(self):
        tailor.the_chips(self.model, "Course: CSE437-19", conversation="student: a")
        self.assertIn("must follow it", self.model.prompts[0])


class TestTheChipsAreAskedForWithTheChat(unittest.TestCase):
    """The service reads the chat the student is in."""

    def setUp(self):
        from campus_pu.config import Settings
        from campus_pu.corpus.pipeline import build_corpus

        import tempfile

        # The chips are held for a while, and a held chip is not asked for
        # again: the hold is emptied so that each test asks for its own.
        tailor.forget()
        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        root = Path(self._tmp.name)
        corpus = root / "corpus"
        corpus.mkdir()
        (corpus / "calendar.txt").write_text(
            "The library opens at nine in the morning.", encoding="utf-8"
        )
        self.settings = Settings.from_env(root=root)
        self.settings.embedding_backend = "hash"
        self.settings.llm_provider = "extractive"
        self.settings.accounts_db = root / "data" / "accounts.db"
        self.settings.accounts_key = root / "data" / "master.key"
        build_corpus(self.settings)

        try:
            from fastapi.testclient import TestClient
        except Exception:  # pragma: no cover - depends on the environment
            self.client = None
            return

        from campus_pu.api.app import create_app

        self.client = TestClient(create_app(self.settings), base_url="http://localhost")
        self.client.post(
            "/signup",
            json={
                "name": "A Student",
                "email": "241000009@student.presidency.edu.bd",
                "password": "a password of their own",
            },
        )

    def tearDown(self):
        if getattr(self, "client", None) is not None:
            # The service is stopped first, so that the account database
            # is closed before the folder it is in is taken away.
            self.client.close()
        self._tmp.cleanup()

    def test_the_chips_are_given_the_conversation_of_the_chat_named(self):
        if self.client is None:
            self.skipTest("the fastapi test client is not available")

        # The student asks PUPA to do something, and that is a turn of
        # the conversation.
        self.client.post(
            "/api/commands/run",
            json={"command": "help", "text": "how do I use this", "session_id": "chat-one"},
        )

        model = _StubModel()
        original = tailor.the_model
        tailor.the_model = lambda settings: model
        try:
            response = self.client.get("/api/suggestions?session_id=chat-one")
        finally:
            tailor.the_model = original
        self.assertEqual(response.status_code, 200)
        self.assertIn("chips", response.json())
        # The model was asked, and what it was asked carries the chat.
        self.assertTrue(model.prompts, "the model was never asked for the chips")
        self.assertIn("CONVERSATION SO FAR", model.prompts[0])
        self.assertIn("how do I use this", model.prompts[0])

    def test_the_chips_of_one_chat_are_not_the_chips_of_another(self):
        if self.client is None:
            self.skipTest("the fastapi test client is not available")

        self.client.post(
            "/api/commands/run",
            json={"command": "help", "text": "how do I use this", "session_id": "chat-two"},
        )
        model = _StubModel()
        original = tailor.the_model
        tailor.the_model = lambda settings: model
        try:
            response = self.client.get("/api/suggestions?session_id=chat-two")
            other = self.client.get("/api/suggestions?session_id=chat-three")
        finally:
            tailor.the_model = original
        self.assertEqual(response.status_code, 200)
        self.assertEqual(other.status_code, 200)
        self.assertIn("chips", response.json())
        # The chat that has said nothing has no conversation, so the
        # model is not told about one.
        self.assertEqual(len(model.prompts), 2)
        self.assertIn("CONVERSATION SO FAR", model.prompts[0])
        self.assertNotIn("CONVERSATION SO FAR", model.prompts[1])


class TestThePage(unittest.TestCase):
    """What the page asks for, and what the row of chips looks like."""

    def setUp(self):
        self.css = (WEB / "styles.css").read_bytes().decode("utf-8")
        self.js = (WEB / "app.js").read_bytes().decode("utf-8")

    def test_the_row_of_chips_is_one_line_that_slides(self):
        """One line, not four.  The wrapping was tried and the student
        was right that it looked ugly -- four lines of chips above the
        chat box read as a wall."""

        block = self.css.split(".palette-chips {")[1].split("}")[0]
        self.assertNotIn("flex-wrap: wrap", block)
        self.assertIn("overflow-x: auto", block)
        self.assertIn("overflow-y: hidden", block)

    def test_the_row_scrolls_to_a_chip(self):
        """A chip that slides in stops where the student can read it."""

        block = self.css.split(".palette-chips {")[1].split("}")[0]
        self.assertIn("scroll-snap-type", block)
        self.assertIn("scroll-snap-align: start", self.css)

    def test_the_scrollbar_of_the_row_is_gone(self):
        self.assertNotIn(".palette-chips::-webkit-scrollbar", self.css)

    def test_the_edge_of_the_row_fades_when_there_is_more(self):
        """A chip that fades out at the edge says "there is more", and
        not "this is broken"."""

        block = self.css.split(".palette-chips {")[1].split("}")[0]
        self.assertIn("--fade-left", block)
        self.assertIn("--fade-right", block)
        self.assertIn("mask-image", block)
        self.assertIn(".palette-chips.more-left", self.css)
        self.assertIn(".palette-chips.more-right", self.css)

    def test_the_page_marks_the_edges(self):
        self.assertIn("function markTheEdges()", self.js)
        self.assertIn('classList.toggle("more-left"', self.js)
        self.assertIn('classList.toggle("more-right"', self.js)

    def test_the_page_marks_the_edges_when_the_row_moves(self):
        self.assertIn('el.paletteChips.addEventListener("scroll", markTheEdges)', self.js)

    def test_the_wheel_slides_the_row(self):
        """The page scrolls away only when the row cannot slide any
        further, which is what a student expects of a row."""

        self.assertIn('addEventListener("scroll", markTheEdges)', self.js)
        self.assertIn('"wheel"', self.js)
        self.assertIn("row.scrollLeft += event.deltaY", self.js)

    def test_the_new_chips_are_at_the_front_and_the_row_is_put_back(self):
        """The student is to see the chips that have just been asked
        for, and not the middle of the row they were reading."""

        self.assertIn("el.paletteChips.scrollLeft = 0;", self.js)

    def test_the_chips_are_asked_for_with_the_chat(self):
        self.assertIn('"/api/suggestions?session_id="', self.js)

    def test_the_chips_are_asked_for_again_after_an_answer(self):
        """The answer has changed what the student would usefully ask next."""

        self.assertIn("loadSuggestions(state.sessionId);", self.js)

    def test_the_chips_of_a_chat_the_student_has_left_are_not_put_on_top(self):
        self.assertIn('if ((state.sessionId || "") !== wanted) return;', self.js)


if __name__ == "__main__":
    unittest.main()
