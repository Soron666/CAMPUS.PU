"""A document the student uploaded is quoted, not refused.

The student taught PUPA a PDF and then asked about it in their own
words -- "how fast does the reservoir fill?" for a lecture that says
"fills the reservoir at 41 cubic metres per hour" -- and was told the
record did not hold it.

What the retrieval showed: the document was the **first** result, every
time, for every wording.  It was not outranked by the official pages.
The gate was what refused, and the gate measures how much of the
question the passages cover in **words** -- and a paraphrase shares no
words: "how fast" is not "41 cubic metres per hour", and "what should
I write about it" is an instruction no document can hold.

So two things are pinned here.

* The document is the answer when the question is asked in the words
  the document uses.  The whole road -- upload, rebuild, ask -- is
  walked in ``test_the_uploaded_pdf_is_answered``.
* The gate's coverage rule still stands for the words it cannot
  match.  A paraphrase is not covered, and a rule that covered every
  paraphrase would cover every passage of the corpus as well -- so
  that is a decision about the gate, and it is not made quietly here.

Nothing about the official corpus moves: a fresh install has no
supplied document in it.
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

THE_LECTURE = (
    "Lecture 7 -- the Zibrandt pump protocol\n"
    "The Zibrandt procedure fills the reservoir at 41 cubic metres per hour.\n"
    "A student who asks about the Zibrandt protocol should answer with the\n"
    "figure 41 cubic metres per hour, and with the name of the lecture."
)

THE_OFFICIAL = (
    "Department of Civil Engineering\n"
    "Environmental engineering, hydrology, irrigation engineering, and water "
    "supply and sanitation are the subjects this department teaches."
)


class DecliningProvider:
    """A model that says it cannot answer.

    The point of the test is what happens **before** the model is asked,
    so this one never gets the chance to answer.
    """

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


class TestTheUploadedDocumentIsQuoted(unittest.TestCase):
    """The gate does not refuse a document the student is holding."""

    def setUp(self) -> None:
        self._tmp = TemporaryDirectory()
        self.root = Path(self._tmp.name)
        documents = self.root / "corpus" / "manual" / "documents"
        documents.mkdir(parents=True)

        (documents / "zibrandt-lecture.txt").write_text(THE_LECTURE, encoding="utf-8")
        (documents / "zibrandt-lecture.meta.json").write_text(
            json.dumps({"title": "zibrandt lecture", "authority": "supplied"}),
            encoding="utf-8",
        )
        (documents / "civil-engineering.txt").write_text(THE_OFFICIAL, encoding="utf-8")
        (documents / "civil-engineering.meta.json").write_text(
            json.dumps(
                {"title": "Department of Civil Engineering", "authority": "official"}
            ),
            encoding="utf-8",
        )

        self.settings = Settings.from_env(root=self.root)
        self.settings.embedding_backend = "hash"
        build_corpus(self.settings)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _assistant(self) -> GroundedAssistant:
        index = IndexStore(self.settings).load()
        retriever = HybridRetriever(index, self.settings)
        return GroundedAssistant(retriever, DecliningProvider(), self.settings)

    def _a_signed_in_student(self):
        """The student is signed in: their own material is theirs to read."""

        from types import SimpleNamespace

        return SimpleNamespace(
            sources=[],
            notes=[],
            topics=[],
            register=[],
            register_rows=[],
            fee_rows=[],
            profile_values=[],
            schedule_rows=[],
            student_id="241000001",
            personal_question=False,
            personal_record_question=False,
            service_question=False,
            signed_out=False,
        )

    def test_the_question_in_the_documents_own_words_is_answered(self):
        assistant = self._assistant()
        answer = assistant.ask(
            "What does the Zibrandt protocol fill the reservoir at?",
            personal=self._a_signed_in_student(),
        )
        self.assertFalse(answer.refused, answer.refusal_reason)
        self.assertIn("41 cubic metres per hour", answer.text)

    def test_a_question_the_document_does_not_hold_is_still_refused(self):
        """The coverage rule stands.

        A paraphrase shares no words with the document, and a rule that
        covered every paraphrase would cover every passage of the
        corpus too.  So the gate refuses, and this pins that it does.
        """

        assistant = self._assistant()
        answer = assistant.ask(
            "How fast does the reservoir fill, and what should I write about it?",
            personal=self._a_signed_in_student(),
        )
        self.assertTrue(answer.refused, answer.text)


if __name__ == "__main__":
    unittest.main()
