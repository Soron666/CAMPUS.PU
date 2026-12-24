"""A failure of the backend is said, not filed under "check the sources".

The faults this pins:

* the answer carries the reason it could not be made -- ``error`` and
  ``failed`` -- and the interface read **neither** of them, so a spent
  allowance, a retired model and a network that was not there all came
  to the student as an empty bubble labelled "answered";
* every warning was shown under one heading, "Check the sources", so a
  failure of the backend read like a fault in the corpus -- and the
  student was sent to look at documents that were never the problem;
* the reason the backend gives is written for whoever is debugging it,
  and the student needs to know whether to wait, to change the model,
  or to come back tomorrow.

So the backend keeps its own notes apart from the warnings about the
sources, and the interface says them under their own heading and says
what can be done about them.
"""

from __future__ import annotations

import unittest
from pathlib import Path

from campus_pu.config import Settings
from campus_pu.corpus.models import Chunk, Document
from campus_pu.corpus.store import CorpusIndex
from campus_pu.grounding.answerer import GroundedAssistant
from campus_pu.llm.provider import LLMProvider, LLMResult
from campus_pu.personal import PersonalContext, PersonalSource
from campus_pu.retrieval.hybrid import HybridRetriever
from campus_pu.textproc import content_tokens

WEB = Path(__file__).resolve().parent.parent / "campus_pu" / "api" / "web"

BODY = (
    "The library opens at nine in the morning and closes at eight in the "
    "evening.  The fine for a book that is late is twenty taka a day."
)


class BrokenProvider(LLMProvider):
    """A backend that is not there, or has no allowance left."""

    name = "broken"

    def __init__(self, error: str = "HTTP 429: the quota for this key is spent") -> None:
        super().__init__("broken-1")
        self.error = error

    def generate(self, prompt, *, system="", temperature=0.1, max_tokens=900):
        return LLMResult(ok=False, provider=self.name, error=self.error)


class WorkingProvider(LLMProvider):
    """A backend that answers."""

    name = "working"

    def __init__(self, text: str = "The library opens at nine. [S1]") -> None:
        super().__init__("working-1")
        self.text = text

    def generate(self, prompt, *, system="", temperature=0.1, max_tokens=900):
        return LLMResult(text=self.text, ok=True, provider=self.name, model=self.model)


def make_assistant(provider: LLMProvider) -> GroundedAssistant:
    """An assistant over a one-chunk fake corpus, with every gate open."""

    settings = Settings.from_env()
    settings.refuse_threshold = 0.0
    settings.refuse_min_lexical = 0.0
    settings.refuse_min_coverage = 0.0
    chunk = Chunk(
        chunk_id="d1#0000",
        doc_id="d1",
        title="Library Handbook",
        text=BODY,
        tokens=content_tokens(BODY),
        page=2,
    )
    document = Document(doc_id="d1", title="Library Handbook", path="x")
    index = CorpusIndex(documents=[document], chunks=[chunk], embeddings=None, manifest={})
    retriever = HybridRetriever(index, settings)
    return GroundedAssistant(retriever, provider, settings)


class TestTheBackendFailureIsSaid(unittest.TestCase):
    """The backend's own notes, apart from the warnings about the sources."""

    def _ask(self, provider: LLMProvider):
        assistant = make_assistant(provider)
        return assistant.ask("When does the library open?")

    def test_a_failure_is_a_failure_and_not_a_refusal(self):
        """A crash must not look like a question nobody could answer."""

        answer = self._ask(BrokenProvider())
        self.assertTrue(answer.failed, "the failure was not marked as one")
        self.assertIn("model backend failure", answer.error)
        self.assertFalse(answer.refused, "a failure was reported as a refusal")

    def test_the_reason_is_in_the_notes_and_not_in_the_warnings(self):
        """The warnings are about the sources.  This is about the backend."""

        answer = self._ask(BrokenProvider())
        notes = " | ".join(answer.backend_notes)
        self.assertIn("The model backend failed", notes)
        self.assertIn("quota", notes)
        for warning in answer.warnings:
            self.assertNotIn(
                "The model backend failed",
                warning,
                "a failure of the backend was filed as a warning about the sources",
            )

    def test_the_notes_travel_with_the_answer(self):
        """The interface can only say it if it is sent."""

        payload = self._ask(BrokenProvider()).to_dict()
        self.assertIn("backend_notes", payload)
        self.assertTrue(payload["backend_notes"])
        self.assertTrue(payload["failed"])
        self.assertTrue(payload["error"])

    def test_a_working_backend_has_no_notes(self):
        """The notes are for when something is wrong."""

        answer = self._ask(WorkingProvider())
        self.assertEqual(answer.backend_notes, [])
        self.assertFalse(answer.failed)
        self.assertEqual(answer.error, "")

    def test_the_notes_are_not_empty_when_the_backend_failed(self):
        """A failure that says nothing is a failure that was swallowed."""

        answer = self._ask(BrokenProvider())
        self.assertTrue(answer.backend_notes)

    def test_failed_backend_quotes_the_calendar_excerpt_not_the_file_list(self):
        """The answer can sit beyond the first window of group files."""

        calendar_line = (
            "Classes start for Day & Evening Students: TEST-ONLY DATE 2027."
        )
        grouped_files = (
            "File: Exam Notice.txt\n"
            + ("Older unrelated notice: examination room and course list.\n" * 90)
            + "From Academic Calendar_Tri_Spring 2027_Final.pdf:\n"
            + "Presidency University Academic Calendar Spring 2027 (Trimester):\n"
            + calendar_line
        )
        personal = PersonalContext(
            sources=[
                PersonalSource(
                    label="P1",
                    title="The files from your groups",
                    text=grouped_files,
                    origin="WhatsApp",
                )
            ],
            personal_question=True,
            personal_record_question=True,
        )

        answer = make_assistant(BrokenProvider()).ask(
            "class start 2027", personal=personal
        )

        self.assertFalse(answer.failed)
        self.assertIn(calendar_line, answer.text)
        self.assertTrue(answer.text.startswith("The files from your groups [P1]:"))
        self.assertLess(len(answer.text), len(grouped_files))


class TestTheInterfaceSaysTheFailure(unittest.TestCase):
    """The page reads the failure and says it."""

    def setUp(self) -> None:
        self.js = (WEB / "app.js").read_text(encoding="utf-8")

    def test_the_failure_is_read(self):
        """The reason was in the payload and was never looked at."""

        self.assertIn("answer.failed", self.js)
        self.assertIn("answer.error", self.js)

    def test_the_failure_has_its_own_heading(self):
        """It is not a warning about the sources."""

        self.assertIn("The model backend failed", self.js)
        self.assertIn('notice-label">The model backend failed', self.js)

    def test_the_notes_of_the_backend_have_their_own_heading(self):
        self.assertIn("answer.backend_notes", self.js)

    def test_the_student_is_told_what_can_be_done(self):
        """The reason is written for whoever is debugging it."""

        self.assertIn("whatToDoAboutTheFailure", self.js)
        self.assertIn("the allowance for this key is used up", self.js.lower())
        self.assertIn("a different model has to be chosen in settings", self.js.lower())

    def test_an_answer_that_was_not_made_is_not_labelled_an_answer(self):
        """The tag said "answered" over an empty bubble."""

        self.assertIn('"not answered"', self.js)

    def test_nothing_is_spoken_when_there_was_no_answer(self):
        """A voice reading an empty answer is a fault of its own."""

        self.assertIn('state.lastSpeech = failed ? ""', self.js)


if __name__ == "__main__":
    unittest.main()
