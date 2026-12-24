"""Greetings are answered, not refused.

A student who types "hi" is not asking a question, so the refusal that the
grounding gate would produce -- "I could not find that in the Presidency
University documents I have" -- is the wrong answer to it.  The greeting
path answers it instead, and it answers it in the same shape as every
other answer: a sentence and a list.

The tests here check the three properties that make this safe:

1. A greeting is answered, and the model is never asked.  The reply is
   built from a fixed template, so it is instant and it cannot be wrong
   about the university.
2. The match has to be the **whole** message.  "hi, what is the fee for
   CSE322?" is a question and still goes down the full path.
3. The reply carries no facts.  No numbers, no citations, no claims about
   the university -- only what the student can ask about.
"""

from __future__ import annotations

import re
import unittest
from unittest import mock

from campus_pu.config import Settings
from campus_pu.corpus.models import Chunk, Document
from campus_pu.corpus.store import CorpusIndex
from campus_pu.greetings import detect_greeting, greeting_reply
from campus_pu.grounding.answerer import GroundedAssistant
from campus_pu.llm.provider import LLMProvider, LLMResult
from campus_pu.retrieval.hybrid import HybridRetriever
from campus_pu.textproc import content_tokens


class CountingProvider(LLMProvider):
    """A provider that records every prompt it is given.

    It exists to prove a negative: that the greeting path never reaches
    the model at all.
    """

    name = "counting"

    def __init__(self) -> None:
        super().__init__("counting-1")
        self.prompts: list[str] = []

    def generate(self, prompt, *, system="", temperature=0.1, max_tokens=900):
        self.prompts.append(prompt)
        return LLMResult(
            text="This model answer must never be used for a greeting.",
            ok=True,
            provider=self.name,
            model=self.model,
        )


def make_index() -> CorpusIndex:
    body = (
        "The tuition fee for the CSE322 course is 3,500 BDT. "
        "Registration for the Spring 2025 semester closes on 15 January. "
        "The examination begins on 22 February."
    )
    chunk = Chunk(
        chunk_id="doc-1#0000",
        doc_id="doc-1",
        title="Academic Calendar",
        text=body,
        ordinal=0,
        page=4,
        section="Fees",
        tokens=content_tokens(body),
    )
    document = Document(
        doc_id="doc-1", title="Academic Calendar", path="x", page_count=10
    )
    return CorpusIndex(documents=[document], chunks=[chunk], embeddings=None, manifest={})


class TestGreetingDetection(unittest.TestCase):
    """What counts as a greeting."""

    def test_hi_is_a_greeting(self):
        greeting = detect_greeting("hi")
        self.assertIsNotNone(greeting)
        self.assertEqual(greeting.kind, "hello")

    def test_punctuation_does_not_change_it(self):
        for text in ("Hello!", "hello.", "(hi)", "  Hi  ", "hey?"):
            self.assertIsNotNone(detect_greeting(text), text)

    def test_the_usual_greetings_are_greetings(self):
        for text in (
            "good morning",
            "good evening",
            "hello there",
            "greetings",
            "salam",
            "assalamu alaikum",
        ):
            self.assertIsNotNone(detect_greeting(text), text)

    def test_a_bangla_greeting_is_a_greeting(self):
        greeting = detect_greeting("হ্যালো")
        self.assertIsNotNone(greeting)
        self.assertTrue(greeting.bangla)

    def test_thanks_and_goodbye_have_their_own_kind(self):
        self.assertEqual(detect_greeting("thanks").kind, "thanks")
        self.assertEqual(detect_greeting("thank you").kind, "thanks")
        self.assertEqual(detect_greeting("bye").kind, "bye")

    def test_how_are_you_is_a_greeting(self):
        self.assertEqual(detect_greeting("how are you?").kind, "how_are_you")

    def test_hello_followed_by_small_talk_is_a_greeting(self):
        for text in (
            "Hi, how are you?",
            "Hello, how are you doing?",
            "hi hello how are you",
            "Hey there, how's it going?",
        ):
            with self.subTest(text=text):
                greeting = detect_greeting(text)
                self.assertIsNotNone(greeting, text)
                self.assertEqual(greeting.kind, "how_are_you")

    def test_a_question_with_a_greeting_in_front_is_not_a_greeting(self):
        """The whole message has to be the greeting.

        A question with "hi" stuck to the front of it is a real question
        and must go down the full path, with the retrieval and the
        citations.
        """

        self.assertIsNone(detect_greeting("hi, what is the fee for CSE322?"))
        self.assertIsNone(detect_greeting("Hello! What are the admission dates?"))
        self.assertIsNone(detect_greeting("hey, tell me about the library"))

    def test_an_ordinary_question_is_not_a_greeting(self):
        self.assertIsNone(detect_greeting("What is the fee for CSE322?"))

    def test_nothing_is_not_a_greeting(self):
        self.assertIsNone(detect_greeting(""))
        self.assertIsNone(detect_greeting("   "))
        self.assertIsNone(detect_greeting("."))


class TestGreetingReply(unittest.TestCase):
    """The shape of the reply."""

    def test_the_reply_is_structured(self):
        """A sentence, then a list the student can pick from.

        The bullets are markdown, so the browser renders them as a list
        rather than as one long paragraph.
        """

        reply = greeting_reply(detect_greeting("hi"))
        bullets = [line for line in reply.split("\n") if line.startswith("- ")]
        self.assertGreaterEqual(len(bullets), 3, reply)
        self.assertTrue(reply.split("\n\n")[0].startswith("Hello"), reply)

    def test_the_reply_makes_no_claim_about_the_university(self):
        """No figures, no citations, no findings.

        A greeting has no evidence behind it, so the reply must not carry
        any: no number that could be a fee, no "[S1]" that points at
        nothing.
        """

        reply = greeting_reply(detect_greeting("hi"))
        self.assertIsNone(re.search(r"\d", reply), reply)
        self.assertNotIn("[S", reply)
        self.assertNotIn("could not find", reply.lower())

    def test_the_reply_is_never_a_refusal(self):
        reply = greeting_reply(detect_greeting("hello"))
        self.assertNotIn("could not find", reply.lower())

    def test_how_are_you_gets_a_natural_reply(self):
        reply = greeting_reply(detect_greeting("hi, how are you?"))
        self.assertIn("doing well", reply.lower())
        self.assertNotIn("could not find", reply.lower())

    def test_a_bangla_greeting_is_answered_in_bangla(self):
        reply = greeting_reply(detect_greeting("হ্যালো"))
        self.assertTrue(re.search(r"[\u0980-\u09FF]", reply), reply)

    def test_thanks_is_one_sentence(self):
        """A thank-you gets a thank-you's worth of words.

        The shape policy says one fact is one sentence; a thank-you is
        not a place for a list of capabilities.
        """

        reply = greeting_reply(detect_greeting("thanks"))
        self.assertNotIn("- ", reply)
        self.assertEqual(len([p for p in reply.split("\n\n") if p.strip()]), 1)


class TestTheAssistantAnswersGreetings(unittest.TestCase):
    """The greeting path, end to end."""

    def _assistant(self, provider) -> GroundedAssistant:
        settings = Settings.from_env()
        settings.refuse_threshold = 0.0
        settings.refuse_min_lexical = 0.0
        index = make_index()
        retriever = HybridRetriever(index, settings)
        return GroundedAssistant(retriever, provider, settings)

    def test_the_model_is_never_asked(self):
        provider = CountingProvider()
        assistant = self._assistant(provider)
        assistant.ask("hi")
        self.assertEqual(provider.prompts, [], "the greeting must not cost a model call")

    def test_the_retriever_is_never_consulted(self):
        """No retrieval either -- that is where the latency would come from."""

        provider = CountingProvider()
        assistant = self._assistant(provider)
        assistant.retriever = mock.Mock()
        assistant.retriever.search.side_effect = AssertionError(
            "a greeting must not trigger a search"
        )
        answer = assistant.ask("hello")
        self.assertFalse(answer.refused)

    def test_the_answer_is_not_a_refusal(self):
        assistant = self._assistant(CountingProvider())
        answer = assistant.ask("hi")
        self.assertFalse(answer.refused)
        self.assertEqual(answer.refusal_reason, "")
        self.assertIn("CAMPUS.PU", answer.text)

    def test_the_answer_has_no_sources(self):
        """Nothing in the reply came from a document, so nothing is cited."""

        assistant = self._assistant(CountingProvider())
        answer = assistant.ask("hi")
        self.assertEqual(answer.sources, [])

    def test_the_stream_answers_with_a_single_event(self):
        assistant = self._assistant(CountingProvider())
        events = list(assistant.ask_stream("hi"))
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["type"], "done")
        self.assertFalse(events[0]["answer"]["refused"])
        self.assertIn("CAMPUS.PU", events[0]["answer"]["answer"])

    def test_a_real_question_still_goes_to_the_model(self):
        """The shortcut must not swallow ordinary questions."""

        provider = CountingProvider()
        assistant = self._assistant(provider)
        assistant.ask("What is the tuition fee for CSE322?")
        self.assertEqual(len(provider.prompts), 1)


if __name__ == "__main__":
    unittest.main()
