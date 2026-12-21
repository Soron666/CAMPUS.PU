"""The unrelated SMS: a question the messages do not answer must not be
answered with them.

The messages passage carries every group's newest message, so a fallback
that quotes it answers any question with a wall of text -- the canteen's
biryani price standing in for an answer about the lab report.  The gate:
the passage is quoted only when the messages hold at least two of the
question's content words, or when the question is about the contents of
the student's own service.
"""

from __future__ import annotations

import unittest
from typing import Any

from campus_pu.grounding.answerer import GroundedAssistant, PreparedAnswer
from campus_pu.personal import PersonalSource


def _assistant() -> GroundedAssistant:
    """An assistant whose provider never matters: the gate runs before it."""

    class _Provider:
        name = "stub"
        model = "stub-1"

    class _Search:
        sufficient = True
        confidence = 0.9

        def to_dict(self) -> dict[str, Any]:
            return {}

    assistant = GroundedAssistant.__new__(GroundedAssistant)
    assistant.provider = _Provider()  # type: ignore[assignment]
    return assistant


def _prepared(question: str, *, service: bool = False) -> PreparedAnswer:
    prepared = PreparedAnswer.__new__(PreparedAnswer)
    prepared.question = question
    prepared.groups = None
    prepared.service_question = service
    prepared.personal_question = True
    return prepared


def _messages_source() -> PersonalSource:
    lines = [
        "  Message from someone in the group in CSE401 Software Engineering on 2026-12-12T09:31:00: bhai assignment submitted hobe tomorrow morning, lab report too",
        "  Message from someone in the group in CSE403 Database Systems on 2026-12-12T10:02:00: canteen er biryani 120 taka aaj, koi asbe?",
        "  Message from someone in the group in CSE405 Data Structures on 2026-12-12T11:15:00: class 2 bonge, gym e deka hobe",
    ]
    header = "Your WhatsApp messages (3 from your groups, 3 matching your question)"
    return PersonalSource(
        label="P1",
        title="Your WhatsApp messages",
        text=header + "\n" + "\n".join(lines),
        origin="WhatsApp",
        locator="WhatsApp messages",
    )


class TestTheMessagesDoNotAnswer(unittest.TestCase):
    def setUp(self) -> None:
        self.assistant = _assistant()
        self.source = _messages_source()

    def test_a_question_the_messages_answer_is_relevant(self):
        prepared = _prepared("Did they post the lab report?")
        self.assertFalse(self.assistant._the_messages_do_not_answer(prepared, self.source))

    def test_a_question_the_messages_do_not_answer_is_not(self):
        prepared = _prepared("What is the best laptop for video editing?")
        self.assertTrue(self.assistant._the_messages_do_not_answer(prepared, self.source))

    def test_a_service_question_is_always_answered_by_the_messages(self):
        prepared = _prepared("What did they say in the group?", service=True)
        self.assertFalse(self.assistant._the_messages_do_not_answer(prepared, self.source))

    def test_the_honest_nothing_yet_passes_the_gate(self):
        source = PersonalSource(
            label="P1",
            title="Your WhatsApp messages",
            text="Your WhatsApp messages\nNo message has arrived on the linked phone for this account yet.",
            origin="WhatsApp",
            locator="WhatsApp messages",
        )
        prepared = _prepared("What is in my inbox?")
        self.assertFalse(self.assistant._the_messages_do_not_answer(prepared, source))

    def test_a_non_messages_passage_is_never_gated(self):
        source = PersonalSource(
            label="P2",
            title="Your SIMS schedule",
            text="Your SIMS schedule\nMonday 9:00 CSE401, Tuesday 10:30 CSE403.",
            origin="SIMS",
            locator="Schedule",
        )
        prepared = _prepared("What is my next class?")
        self.assertFalse(self.assistant._the_messages_do_not_answer(prepared, source))

    def test_one_shared_word_is_a_coincidence(self):
        # "the" is in every passage's scaffolding; a gate that counts
        # it would let any question through.
        source = PersonalSource(
            label="P1",
            title="Your WhatsApp messages",
            text="Your WhatsApp messages (2 from your groups)\n"
            "  Message from someone in the group in CSE401 on 2026-12-12T09:31:00: biryani 120 taka",
            origin="WhatsApp",
            locator="WhatsApp messages",
        )
        prepared = _prepared("What is the library doing?")
        self.assertTrue(self.assistant._the_messages_do_not_answer(prepared, source))


if __name__ == "__main__":
    unittest.main()