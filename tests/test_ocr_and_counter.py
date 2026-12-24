"""A scanned page, and a question asked back.

Two things a student can hit, and both of them are the assistant
failing in a way that looks like the assistant working.

**A document that is a picture of a document.**  A PDF that was
photographed or scanned carries no characters: it is a picture of
characters.  The corpus loader pulls characters out of a file, so a
scanned page arrives empty, and the student is told their document held
no answer.  The page has to be **read as an image**, with OAR-OCR and
with Tesseract.

**An answer that is a question.**  "Which batch do you mean -- Day,
Weekend or Evening?" is a reasonable question to ask a person and a
poor answer to give a student who has already said "the BSc in CSE
programme".  A counter-question is treated as a non-answer, so the paths
that answer a question the model did not answer are the paths that
answer it.
"""

from __future__ import annotations

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

from campus_pu.corpus import ocr
from campus_pu.corpus.loaders import _load_image_pages, load_document
from campus_pu.config import Settings
from campus_pu.corpus.models import Chunk, Document
from campus_pu.corpus.store import CorpusIndex
from campus_pu.grounding import counter
from campus_pu.grounding.answerer import GroundedAssistant
from campus_pu.llm.provider import LLMProvider, LLMResult
from campus_pu.retrieval.hybrid import HybridRetriever
from campus_pu.textproc import content_tokens

ROW_ONE = (
    "SL: 1; Date: 19 January 27 Tuesday; Course Code: EEE311; Section: 16; "
    "Time: 2:15 PM - 3:45 PM; Total Students: 27; Room: 404; "
    "Course Teacher: rakibuddin"
)
ROW_TWO = (
    "SL: 2; Date: 19 January 27 Tuesday; Course Code: EEE312; Section: 15; "
    "Time: 2:15 PM - 3:45 PM; Total Students: 48; Room: 307; "
    "Course Teacher: mostakim"
)

QUESTION = "when is my EEE311 lab exam?"


class _CounterProvider(LLMProvider):
    """A model that asks the student a question instead of answering."""

    name = "counter"

    def __init__(self) -> None:
        super().__init__("counter-1")
        self.text = "Which batch do you mean -- Day, Weekend or Evening?"

    def generate(self, prompt, *, system="", temperature=0.1, max_tokens=900):
        return LLMResult(text=self.text, ok=True, provider=self.name, model=self.model)


def _index() -> CorpusIndex:
    body = f"{ROW_ONE}\n\n{ROW_TWO}"
    chunk = Chunk(
        chunk_id="lab#0000",
        doc_id="lab",
        title="LAB Exam routine",
        text=body,
        ordinal=0,
        page=1,
        section="Table 1",
        tokens=content_tokens(body),
        authority="supplied",
    )
    document = Document(
        doc_id="lab",
        title="LAB Exam routine",
        path="corpus/manual/documents/lab-exam-routine.pdf",
        page_count=1,
        authority="supplied",
    )
    return CorpusIndex(
        documents=[document], chunks=[chunk], embeddings=None, manifest={}
    )


class TestWhichScript(unittest.TestCase):
    def test_the_script_of_a_line_of_text(self):
        self.assertEqual(ocr.script_of("Hello there, this is a notice"), "latin")
        self.assertEqual(ocr.script_of("مرحبا بك في الجامعة"), "ara")
        self.assertEqual(ocr.script_of("আমার ফলাফল কত"), "ben")

    def test_numbers_are_not_a_script(self):
        self.assertEqual(ocr.script_of("2026 18 Dec 10:30"), "latin")

    def test_the_hint_comes_from_the_name(self):
        self.assertEqual(
            ocr.hint_from(Path("admission_notice_arabic.png")), "latin"
        )


class TestTheEngines(unittest.TestCase):
    def test_the_engines_are_found_wherever_they_are_installed(self):
        """Tesseract and OAR are installed outside the PATH of the service.

        Tesseract's installer does not always put it on the PATH of the
        shell that is already open, and a Rust toolchain installs its
        binaries into the user's own folder.  A service that inherited an
        old PATH would find neither, and a scanned document would then
        be a document nobody can read.
        """

        # Tesseract: the binary is found by its known location.
        self.assertTrue(ocr.tesseract_path())
        # The language data is found either beside the binary or in this
        # project's own tools/tessdata.
        self.assertTrue(ocr.tessdata_path())
        self.assertIn("tesseract", ocr.installed_engines())

    def test_a_machine_with_no_engine_says_so(self):
        """Nothing installed is not a crash: it is a fact."""

        report = ocr.engine_report()
        self.assertIn("engines", report)
        self.assertEqual(report["available"], bool(report["engines"]))

    def test_reading_a_page_with_no_engine_raises_a_clear_error(self):
        # Force the negative path so this test is stable on machines with OCR.
        with mock.patch.object(ocr, "installed_engines", return_value=[]):
            with TemporaryDirectory() as folder:
                target = Path(folder) / "page.png"
                target.write_bytes(b"\x89PNG\r\n\x1a\n")
                with self.assertRaisesRegex(RuntimeError, "no OCR engine is installed"):
                    ocr.read_image(target)

    def test_the_first_engine_that_answers_is_the_one_that_is_used(self):
        """The chain is OAR first, then Tesseract, and both see one picture."""

        calls: list[str] = []

        original_installed = ocr.installed_engines
        original_oar = ocr._run_oar
        original_tesseract = ocr._run_tesseract
        try:
            ocr.installed_engines = lambda: ["oar", "tesseract"]
            ocr._run_oar = lambda image, script: calls.append("oar") or "OAR text"
            ocr._run_tesseract = (
                lambda image, script: calls.append("tesseract") or "Tesseract text"
            )
            with TemporaryDirectory() as folder:
                target = Path(folder) / "page.png"
                target.write_bytes(b"\x89PNG\r\n\x1a\n")
                page = ocr.read_image(target)
            self.assertEqual(page.text, "OAR text")
            self.assertEqual(page.engine, "oar")
            self.assertEqual(calls, ["oar"])
        finally:
            ocr.installed_engines = original_installed
            ocr._run_oar = original_oar
            ocr._run_tesseract = original_tesseract

    def test_the_second_engine_is_used_when_the_first_reads_nothing(self):
        original_installed = ocr.installed_engines
        original_oar = ocr._run_oar
        original_tesseract = ocr._run_tesseract
        try:
            ocr.installed_engines = lambda: ["oar", "tesseract"]
            ocr._run_oar = lambda image, script: ""
            ocr._run_tesseract = lambda image, script: "Tesseract text"
            with TemporaryDirectory() as folder:
                target = Path(folder) / "page.png"
                target.write_bytes(b"\x89PNG\r\n\x1a\n")
                page = ocr.read_image(target)
            self.assertEqual(page.text, "Tesseract text")
            self.assertEqual(page.engine, "tesseract")
        finally:
            ocr.installed_engines = original_installed
            ocr._run_oar = original_oar
            ocr._run_tesseract = original_tesseract


class TestAPictureOfADocument(unittest.TestCase):
    def test_a_picture_with_no_engine_comes_back_empty_and_says_nothing(self):
        """It must not be dropped silently: the loader reports nothing held."""

        with TemporaryDirectory() as folder:
            target = Path(folder) / "notice.png"
            target.write_bytes(b"\x89PNG\r\n\x1a\n")
            pages, title = _load_image_pages(target)
            self.assertEqual(pages, [])
            self.assertTrue(title)

    def test_the_loader_takes_a_picture_when_it_can_read_one(self):
        original = ocr.read_image
        original_available = ocr.available
        try:
            ocr.available = lambda: True
            ocr.read_image = lambda path, script="latin": ocr.OcrPage(
                page=1, text="The exam is on 18 January 27", engine="oar"
            )
            with TemporaryDirectory() as folder:
                target = Path(folder) / "notice.png"
                target.write_bytes(b"\x89PNG\r\n\x1a\n")
                document = load_document(target)
                self.assertEqual(document.source_type, "image")
                self.assertIn("18 January 27", document.text)
        finally:
            ocr.read_image = original
            ocr.available = original_available


class TestACounterQuestion(unittest.TestCase):
    def test_a_question_back_is_recognised(self):
        for text in (
            "Which batch do you mean -- Day, Weekend or Evening?",
            "Do you mean your CGPA or your attendance?",
            "Sure. Which course do you mean?",
        ):
            self.assertTrue(counter.is_counter_question(text), text)

    def test_an_answer_is_not_a_counter_question(self):
        for text in (
            "Your exam is on the 18th [S1].",
            "Your exam is on the 18th. Which other courses do you want?",
            "The fee is 7,47,800/- [S1].",
            "The fee is 7,47,800/- [S1]. Anything else?",
        ):
            self.assertFalse(counter.is_counter_question(text), text)

    def test_an_empty_answer_is_not_a_counter_question(self):
        self.assertFalse(counter.is_counter_question(""))
        self.assertFalse(counter.is_counter_question("   "))


class TestACounterQuestionNeverReachesTheStudent(unittest.TestCase):
    """The question back is not an answer, and the student must not get one."""

    def _assistant(self) -> GroundedAssistant:
        settings = Settings.from_env()
        settings.refuse_threshold = 0.0
        settings.refuse_min_lexical = 0.0
        retriever = HybridRetriever(_index(), settings)
        return GroundedAssistant(retriever, _CounterProvider(), settings)

    def test_the_row_is_quoted_instead_of_the_question(self):
        answer = self._assistant().ask(QUESTION)

        self.assertNotIn("Which batch do you mean", answer.text)
        self.assertIn("EEE311", answer.text)
        self.assertIn("2:15 PM - 3:45 PM", answer.text)

    def test_the_warning_says_what_was_asked_back(self):
        answer = self._assistant().ask(QUESTION)

        joined = " ".join(answer.warnings)
        self.assertIn("asked a question back", joined)


if __name__ == "__main__":
    unittest.main()
