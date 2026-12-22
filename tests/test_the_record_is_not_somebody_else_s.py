"""A personal question is answered from the student's own rows, or refused.

The student asked "what is my CGPA" while signed out and was told their
CGPA is 3.65 -- a number from a scanned marksheet in the corpus that
belongs to a classmate.  The marksheet was taught to the corpus, its
text carries the word "CGPA", and every path that looks for a quotable
row was ready to quote it: the row that carries the question's
distinctive word, the row the course code pins, and the document the
question names.  All three are held to the same rule now: the row
quoted for a personal question has to be the student's own -- the
register's join says so, or the id printed beside the row does -- and
when nobody is signed in there is no join and no id, so nothing in the
corpus can be their row and the honest answer is to sign in.

The refusal itself carried the leak too: its source list showed the
marksheet, as though the marksheet were evidence for the refusal.  A
refusal shows no sources; the documents that were looked at and set
aside stay in the retrieval list for anyone who wants to see them.
"""

from __future__ import annotations

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from campus_pu.config import Settings
from campus_pu.corpus.pipeline import build_corpus
from campus_pu.corpus.store import IndexStore
from campus_pu.grounding.answerer import GroundedAssistant
from campus_pu.retrieval.hybrid import HybridRetriever

THE_FOREIGN_MARKSHEET = (
    "Scan of a transcript -- semester marks and CGPA\n"
    "Id: 241000777\n"
    "Name: Md. Abu Sad Faysal\n"
    "CGPA 3.65 on a scale of 4.00\n"
    "CSE403-17  241000777  Md. Abu Sad Faysal  3.70"
)

THE_OWN_MARKSHEET = (
    "Scan of a transcript -- semester marks and CGPA\n"
    "Id: 241337037\n"
    "Name: Md. Ragib Shahriyar Soron\n"
    "CGPA 3.85 on a scale of 4.00"
)

THE_OFFICIAL = (
    "Controller of Examinations\n"
    "Results are published after the semester ends.  A transcript is "
    "issued by the Controller of Examinations on request."
)


class DecliningProvider:
    """A model that is never reached: the gate refuses before it is asked."""

    name = "declining"
    model = "declining-1"

    def generate(self, prompt, **kwargs):
        class Result:
            ok = False
            text = ""
            provider = "declining"
            model = "declining-1"
            error = "the model said no"

        return Result()

    def generate_stream(self, prompt, **kwargs):
        return iter(())


class AnsweringProvider:
    """A model that answers, and keeps the prompts it was handed."""

    name = "answering"
    model = "answering-1"

    def __init__(self, text: str = "Your CGPA is 3.85 on a scale of 4.00.") -> None:
        self.text = text
        self.prompts: list[str] = []

    def generate(self, prompt, **kwargs):
        self.prompts.append(prompt)
        answer = self.text  # bound to a local so the class body can read it

        class Result:
            ok = True
            text = answer
            provider = "answering"
            model = "answering-1"
            error = ""

        return Result()

    def generate_stream(self, prompt, **kwargs):
        return iter(())


class TestTheRecordIsNotSomebodyElseS(unittest.TestCase):
    """A classmate's marksheet is not the student's CGPA."""

    def setUp(self) -> None:
        self._tmp = TemporaryDirectory()
        self.root = Path(self._tmp.name)
        documents = self.root / "corpus" / "manual" / "documents"
        documents.mkdir(parents=True)

        (documents / "class-transcript.txt").write_text(
            THE_FOREIGN_MARKSHEET, encoding="utf-8"
        )
        (documents / "class-transcript.meta.json").write_text(
            json.dumps({"title": "CGPA Transcript", "authority": "supplied"}),
            encoding="utf-8",
        )
        (documents / "own-transcript.txt").write_text(
            THE_OWN_MARKSHEET, encoding="utf-8"
        )
        (documents / "own-transcript.meta.json").write_text(
            json.dumps({"title": "My Transcript", "authority": "supplied"}),
            encoding="utf-8",
        )
        (documents / "controller.txt").write_text(THE_OFFICIAL, encoding="utf-8")
        (documents / "controller.meta.json").write_text(
            json.dumps(
                {"title": "Controller of Examinations", "authority": "official"}
            ),
            encoding="utf-8",
        )

        self.settings = Settings.from_env(root=self.root)
        self.settings.embedding_backend = "hash"
        build_corpus(self.settings)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _assistant(self, provider=None) -> GroundedAssistant:
        index = IndexStore(self.settings).load()
        retriever = HybridRetriever(index, self.settings)
        return GroundedAssistant(
            retriever, provider or DecliningProvider(), self.settings
        )

    def _a_student(
        self,
        *,
        signed_out: bool,
        student_id: str = "",
        record_question: bool = True,
    ):
        """The question is personal and about the record; the record is empty."""

        from types import SimpleNamespace

        return SimpleNamespace(
            sources=[],
            notes=[],
            topics=["results"],
            register=[],
            register_rows=[],
            fee_rows=[],
            profile_values=[],
            schedule_rows=[],
            exam_rows=[],
            web_notes=[],
            student_id=student_id,
            personal_question=True,
            personal_record_question=record_question,
            service_question=False,
            signed_out=signed_out,
        )

    def test_signed_out_cgpa_is_refused_not_answered_from_the_class_sheet(self):
        assistant = self._assistant()
        answer = assistant.ask(
            "what is my CGPA", personal=self._a_student(signed_out=True)
        )
        self.assertTrue(answer.refused, f"{answer.refusal_reason}: {answer.text}")
        self.assertIn("sign in", answer.text.lower())
        self.assertNotIn("3.65", answer.text)
        self.assertNotIn("Faysal", answer.text)
        self.assertEqual(answer.sources, [])

    def test_signed_out_marks_for_a_course_are_refused_too(self):
        assistant = self._assistant()
        answer = assistant.ask(
            "my marks CSE403", personal=self._a_student(signed_out=True)
        )
        self.assertTrue(answer.refused, f"{answer.refusal_reason}: {answer.text}")
        self.assertNotIn("3.70", answer.text)
        self.assertNotIn("Faysal", answer.text)
        self.assertEqual(answer.sources, [])

    def test_a_question_that_names_the_scan_is_refused_as_well(self):
        assistant = self._assistant()
        answer = assistant.ask(
            "my cgpa transcript", personal=self._a_student(signed_out=True)
        )
        self.assertTrue(answer.refused, f"{answer.refusal_reason}: {answer.text}")
        self.assertNotIn("3.65", answer.text)
        self.assertEqual(answer.sources, [])

    def test_the_model_s_own_decline_carries_no_sources(self):
        """Rule 229 on the model-decline path too.

        A personal question whose classification does not name the
        record reaches the model, and a model that answers "I could not
        find that" is refused -- and the refusal used to arrive with the
        corpus's source list under it, as though the sources were the
        answer.  The list is empty now.
        """

        provider = AnsweringProvider(
            text="I could not find that in the sources I was given."
        )
        assistant = self._assistant(provider)
        answer = assistant.ask(
            "what is my CGPA",
            personal=self._a_student(signed_out=True, record_question=False),
        )
        self.assertTrue(answer.refused, f"{answer.refusal_reason}: {answer.text}")
        self.assertIn("sign in", answer.text.lower())
        self.assertEqual(answer.sources, [])

    def test_signed_in_the_own_row_answers(self):
        provider = AnsweringProvider()
        assistant = self._assistant(provider)
        answer = assistant.ask(
            "what is my CGPA",
            personal=self._a_student(signed_out=False, student_id="241337037"),
        )
        self.assertFalse(answer.refused, f"{answer.refusal_reason}: {answer.text}")
        self.assertIn("3.85", answer.text)
        self.assertNotIn("3.65", answer.text)
        self.assertNotIn("Faysal", answer.text)
        self.assertTrue(provider.prompts)


if __name__ == "__main__":
    unittest.main()
