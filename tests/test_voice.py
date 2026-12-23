"""The voice: the microphone that takes the question, and the speaker
that reads the answer.

Neither is required for the assistant to work.  A question typed in the
box is a question like any other, and an answer on screen is an answer
like any other.  What the tests here check is that the voice degrades
honestly rather than breaking:

1. **The text that is spoken is the answer without the furniture.**  The
   citations, the tables and the markdown are for the eye; read aloud
   they are noise.
2. **A missing voice is reported, not invented.**  The capability says
   whether there is a voice, and the endpoint says so rather than
   returning silence.
3. **The interface asks for the voice only when it is there.**  The
   buttons for the microphone and the speaker are hidden until the
   browser says it can do them.

The local voice is Windows' own speech synthesiser, so the tests for it
are written to pass on any machine: they check the *reporting*, not the
sound.
"""

from __future__ import annotations

import unittest
from pathlib import Path

from campus_pu import voice


class TestSpeechText(unittest.TestCase):
    """What is worth saying out loud."""

    def test_the_answer_itself_is_kept(self):
        self.assertEqual(
            voice.speech_text("The exam fee is 1,200 BDT."), "The exam fee is 1,200 BDT."
        )

    def test_the_citations_are_taken_out(self):
        text = voice.speech_text("The exam fee is 1,200 BDT [S1].")
        self.assertNotIn("[S1]", text)
        self.assertIn("1,200 BDT", text)

    def test_the_table_rows_are_taken_out(self):
        text = voice.speech_text(
            "| Course | Section |\n| --- | --- |\n| CSE403 | 17 |"
        )
        self.assertNotIn("CSE403", text)

    def test_the_markdown_is_taken_out(self):
        text = voice.speech_text("**Fees**\n- 1,200 BDT")
        self.assertNotIn("**", text)
        self.assertNotIn("- ", text)

    def test_the_urls_are_taken_out(self):
        text = voice.speech_text("See https://example.edu.bd/cse for more.")
        self.assertNotIn("http", text)

    def test_an_empty_answer_is_empty(self):
        self.assertEqual(voice.speech_text(""), "")


class TestCapability(unittest.TestCase):
    """What the interface needs to know about the voice."""

    def test_the_capability_says_whether_there_is_a_voice(self):
        capability = voice.capability()
        self.assertIn("available", capability)
        self.assertIsInstance(capability["available"], bool)

    def test_the_capability_carries_a_note_for_the_student(self):
        capability = voice.capability()
        self.assertTrue(capability["note"])

    def test_a_machine_with_no_voice_says_so(self):
        """The note has to be honest on a machine without a voice."""

        capability = voice.capability()
        if not capability["available"]:
            self.assertIn("browser", capability["note"].lower())
            self.assertEqual(capability["voices"], [])
        else:
            self.assertTrue(capability["engine"])


class TestTheVoiceIsOptional(unittest.TestCase):
    """Nothing here is allowed to break the assistant."""

    def test_synthesising_without_a_voice_returns_nothing(self):
        """No voice is not a crash: it is an empty result."""

        if voice.local_voice_available():
            self.skipTest("this machine has a local voice")
        try:
            data = voice.synthesise("Hello")
        except voice.VoiceUnavailable:
            data = b""
        self.assertEqual(data, b"")

    def test_an_empty_text_is_not_spoken(self):
        self.assertEqual(voice.synthesise(""), b"")


class TestThePlainAnswer(unittest.TestCase):
    """The JSON API can speak the answer too.

    The streaming endpoint has always carried the speech text, because
    that is the one the browser uses.  The plain one dropped it, so a
    client of ``/ask`` could not speak the answer without taking the
    text apart itself -- and the rule for what is worth saying was then
    in two places instead of one.
    """

    def test_the_answer_carries_what_should_be_said(self):
        from campus_pu.grounding.answerer import Answer

        answer = Answer(question="What is the fee?", text="The fee is 1,200 BDT [S1].")
        body = answer.to_dict()
        self.assertIn("speech", body)
        self.assertNotIn("[S1]", body["speech"])
        self.assertIn("1,200 BDT", body["speech"])

    def test_the_json_answer_has_a_speech_field(self):
        from campus_pu.api.app import AskResponse

        fields = getattr(AskResponse, "model_fields", None)
        if fields is None:  # pragma: no cover - pydantic v1
            fields = AskResponse.__fields__
        self.assertIn("speech", fields)


try:
    from fastapi.testclient import TestClient

    HAS_CLIENT = True
except Exception:  # pragma: no cover - depends on the environment
    HAS_CLIENT = False


@unittest.skipUnless(HAS_CLIENT, "fastapi test client is not available")
class TestTheVoiceEndpoints(unittest.TestCase):
    """The two endpoints the interface talks to."""

    def setUp(self):
        from campus_pu.api.app import create_app
        from campus_pu.config import Settings
        from tempfile import TemporaryDirectory

        self._tmp = TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.settings = Settings.from_env(root=self.root)
        self.client = TestClient(create_app(self.settings), base_url="http://localhost")

    def tearDown(self):
        self._tmp.cleanup()

    def test_the_capability_is_reported(self):
        response = self.client.get("/api/voice")
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertIn("available", payload)
        self.assertIn("note", payload)

    def test_speaking_nothing_is_refused(self):
        response = self.client.post("/api/voice/speak", json={"text": "   "})
        self.assertEqual(response.status_code, 400)

    def test_the_voice_endpoint_does_not_leak_a_stack_trace(self):
        """A machine without a voice says so, and nothing more."""

        response = self.client.post("/api/voice/speak", json={"text": "Hello"})
        if response.status_code == 503:
            self.assertIn("voice", response.json()["detail"].lower())
        else:
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.headers["content-type"], "audio/wav")

    def test_the_composer_carries_the_voice_buttons(self):
        """The buttons are in the page, hidden until the browser says
        it can do them."""

        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn('id="micBtn"', response.text)
        self.assertIn('id="speakBtn"', response.text)
        self.assertIn('id="langBtn"', response.text)


if __name__ == "__main__":
    unittest.main()
