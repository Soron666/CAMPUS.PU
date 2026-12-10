"""The student is saying they are in another section.

The student asked "next exam" and was told CSE403 is section 17, on
11 Dec.  26.  They sent their own admit card -- it says 18 Dec, 26 --
and then typed the only thing left to type:

    i am section 19 403

and the answer was **"I could not find that in the Presidency University
documents I have"**.  The one answer that helps nobody.

Two things were wrong with that:

* **the message was not read as a correction.**  It carries no word of
  complaint -- there is no "wrong" in it -- but it gives a course and a
  section, and the answer gave that course a different section.  That is
  the student saying that the answer named the wrong section, and the
  last question is asked again;
* **the correction was thrown away.**  The last question is asked again
  without the student's words, so the model has no way of knowing that
  the answer it is about to write is a *second* one -- and it writes the
  first one again, which is the answer that was objected to.

So the words go into the prompt, and the model is told to check the
answer against the sources rather than to repeat it.

Run:
    python run_tests.py
"""

from __future__ import annotations

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from campus_pu.config import Settings
from campus_pu.conversation import Conversation, is_correction
from campus_pu.corpus.pipeline import build_corpus
from campus_pu.grounding.answerer import build_assistant
from campus_pu.llm.provider import LLMResult
from campus_pu.retrieval.hybrid import HybridRetriever


class TestTheCorrectionIsRecognised(unittest.TestCase):
    """A course and a section the answer did not give."""

    PREVIOUS_QUESTION = "next exam"
    PREVIOUS_ANSWER = (
        "answered from your record\n"
        "CSE403, section 17, 11 Dec. 26 2026, 8:00 AM - 10:00 AM, "
        "Room 614, teacher shasanul\n"
        "CSE401, section 19, 18 Dec. 26 Friday, 10:30 AM - 12:30 PM, "
        "Room 324, teacher sumayiar"
    )

    def correction(self, text: str) -> bool:
        return is_correction(text, self.PREVIOUS_QUESTION, self.PREVIOUS_ANSWER)

    def test_the_correction_the_student_typed(self):
        self.assertTrue(self.correction("i am section 19 403"))
        self.assertTrue(self.correction("I am in 403 section 19"))
        self.assertTrue(self.correction("its section 19 for cse403"))

    def test_the_section_the_answer_gave_agrees_with_it(self):
        """Saying the section the answer already gave is not a correction."""

        self.assertFalse(self.correction("i am section 17 403"))

    def test_a_question_is_never_a_correction(self):
        self.assertFalse(self.correction("am i in section 19 for 403?"))

    def test_a_course_the_answer_never_named_is_not_a_correction(self):
        self.assertFalse(self.correction("i am section 19 437"))

    def test_a_section_without_a_course_is_not_a_correction(self):
        self.assertFalse(self.correction("i am in section 19"))

    def test_a_room_is_not_a_course(self):
        """"Room 614" is a room, and the answer's room is not a course."""

        self.assertFalse(self.correction("my room is 614, section 19"))

    def test_the_old_corrections_still_work(self):
        """A complaint is still a correction."""

        self.assertTrue(self.correction("that's wrong"))
        self.assertTrue(self.correction("this is not right"))


class TestTheCorrectionReachesThePrompt(unittest.TestCase):
    """The student's own words go into the prompt."""

    def setUp(self):
        self._tmp = TemporaryDirectory()
        root = Path(self._tmp.name)

        corpus = root / "corpus"
        corpus.mkdir()
        (corpus / "cse.txt").write_text(
            "The BSc in CSE programme has 140 credit hours over 8 semesters. "
            "The tuition fee is 3000 taka per credit.",
            encoding="utf-8",
        )

        self.settings = Settings.from_env(root=root)
        self.settings.embedding_backend = "hash"
        self.settings.llm_provider = "extractive"
        build_corpus(self.settings)

        from campus_pu.corpus.store import IndexStore

        store = IndexStore(self.settings)
        loaded = store.load()
        retriever = HybridRetriever(loaded, self.settings)
        self.assistant = build_assistant(self.settings, retriever, _Recording())

    def tearDown(self):
        self._tmp.cleanup()

    def _prompt(self, objection: str) -> str:
        conversation = Conversation()
        conversation.add(
            "next exam",
            "CSE403, section 17, 11 Dec. 26 2026, Room 614, teacher shasanul",
        )
        prepared = self.assistant._prepare(
            "next exam",
            history=conversation,
            again=True,
            objection=objection,
        )
        return prepared.prompt

    def test_the_students_own_words_are_in_the_prompt(self):
        prompt = self._prompt("i am section 19 403")
        self.assertIn("i am section 19 403", prompt)

    def test_the_model_is_told_to_check_rather_than_repeat(self):
        prompt = self._prompt("i am section 19 403")
        self.assertIn("was wrong", prompt)
        self.assertIn("what is actually true", prompt)

    def test_a_first_question_has_no_objection(self):
        """The prompt of a first question does not move."""

        conversation = Conversation()
        prepared = self.assistant._prepare(
            "How many credit hours does the CSE programme have?",
            history=conversation,
        )
        self.assertNotIn("was wrong", prepared.prompt)


class _Recording:
    """A provider that keeps what it was given."""

    name = "recording"

    def __init__(self) -> None:
        self.prompts: list[str] = []

    def generate(self, prompt, *, system="", temperature=0.1, max_tokens=400):
        self.prompts.append(prompt)
        return LLMResult(text="An answer.", ok=True, provider="recording", model="none")


if __name__ == "__main__":
    unittest.main()
