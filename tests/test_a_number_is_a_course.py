"""A number is a course, and the student's own row is found by their id.

Three rules, and all three are about a student's own shorthand.

**A number is a course.**  "my marks 403" is "my CSE403 marks" with the
letters left off, the way a student types on a phone.  The register says
which course the number is, and the corpus writes that course on every
row of the teacher's sheet -- so the question is searched for with the
code, and the gate is asked about the question as the corpus writes it.
Before that, the answer to "my marks 403" was the register: a list of
six course codes, and not a mark.

**One letter out is one course.**  "my CSC 403 result" is CSE403 with a
letter gone wrong on a phone keyboard, and the student is not helped by
being told their record holds no result for it.  A digit is not a
letter: CSE403 and CSE401 are two courses and stay two courses.

**The student's own row is found by their id.**  A marks sheet holds a
row for every student of the class, and the register cannot say which of
those rows is the student's -- the id can, because the sheet prints it
beside every row.  And two copies of the same sheet are often in the
phone: the teacher posts it, and posts it again after a mark is filled
in.  The row of the first copy stops before the mark, and a row that is
the beginning of another row is that row before it was filled in -- so
the fuller row is the answer, and the unfinished one is left out.

Run:
    python run_tests.py
"""

from __future__ import annotations

import unittest
from types import SimpleNamespace

from campus_pu.config import Settings
from campus_pu.corpus.models import Chunk, Document
from campus_pu.corpus.store import CorpusIndex
from campus_pu.grounding.answerer import GroundedAssistant, _names_the_student
from campus_pu.llm.provider import LLMProvider, LLMResult
from campus_pu.personal import (
    RegisteredCourse,
    _one_character_out,
    _student_id_of,
    the_course_of_a_bare_number,
    with_the_course_named,
)
from campus_pu.retrieval.hybrid import HybridRetriever
from campus_pu.textproc import content_tokens

STUDENT_ID = "241337037"

#: The row of the teacher's first sheet: the student is on it, and the
#: mark has not been written in yet.
ROW_BEFORE = (
    "CSE403-17 Evaluations No.: 9; Id: 241337037; "
    "Student Name: Md.Ragib Shriyer Soron"
)
#: The row of the teacher's second sheet: the same row, filled in.
ROW_AFTER = (
    "CSE403-17 Evaluations No.: 9; Id: 241337037; "
    "Student Name: Md.Ragib Shriyer Soron; Mid Exam: 25"
)
#: Somebody else's row, on the same sheet.
ROW_OTHER = (
    "CSE403-17 Evaluations No.: 10; Id: 241386038; "
    "Student Name: Md. Arif Hosen; Mid Exam: 22"
)


class DecliningProvider(LLMProvider):
    """A model that reads the passage and declines to answer."""

    name = "declining"

    def __init__(self, text: str = "I could not find that in the Presidency University documents I have."):
        super().__init__("declining-1")
        self.text = text

    def generate(self, prompt, *, system="", temperature=0.1, max_tokens=900):
        return LLMResult(text=self.text, ok=True, provider=self.name, model=self.model)


class TestTheNumberIsACourse(unittest.TestCase):
    """A course named by its number alone is the course the register holds."""

    REGISTER = [
        ("CSE401", "Fall-26"),
        ("CSE402", "Fall-26"),
        ("CSE403", "Fall-26"),
        ("CSE437", "Fall-26"),
    ]

    def test_a_bare_number_is_the_course_of_the_running_semester(self):
        code = the_course_of_a_bare_number("my marks 403", self.REGISTER)
        self.assertEqual(code, "CSE403")

    def test_a_number_that_is_not_a_course_matches_nothing(self):
        """A room is not a course."""

        self.assertEqual(the_course_of_a_bare_number("my marks 999", self.REGISTER), "")

    def test_a_question_without_a_number_matches_nothing(self):
        self.assertEqual(the_course_of_a_bare_number("my marks", self.REGISTER), "")

    def test_two_courses_of_the_same_semester_are_not_narrowed(self):
        """Two courses and one number: the whole list is better than a guess."""

        register = [("EEC403", "Fall-26"), ("CSE403", "Fall-26")]
        self.assertEqual(the_course_of_a_bare_number("my marks 403", register), "")

    def test_the_course_of_the_running_semester_wins(self):
        """The course the student is sitting in now is the one they mean."""

        register = [("PME403", "Spring-24"), ("CSE403", "Fall-26")]
        self.assertEqual(the_course_of_a_bare_number("my marks 403", register), "CSE403")

    def test_the_question_is_written_the_way_the_corpus_writes_it(self):
        """The gate is asked about "CSE403", because the corpus says that."""

        self.assertEqual(
            with_the_course_named("my marks 403", "CSE403"), "my marks CSE403"
        )

    def test_another_number_in_the_question_is_left_alone(self):
        written = with_the_course_named("my marks 403 in room 701", "CSE403")
        self.assertEqual(written, "my marks CSE403 in room 701")


class TestOneLetterOut(unittest.TestCase):
    """One letter typed wrong is one course; one digit typed wrong is another."""

    def test_one_letter_out_is_the_same_course(self):
        self.assertTrue(_one_character_out("CSC403", "CSE403"))

    def test_one_digit_out_is_another_course(self):
        """CSE403 and CSE401 are two courses, and they stay two courses."""

        self.assertFalse(_one_character_out("CSE403", "CSE401"))

    def test_two_letters_out_is_another_course(self):
        self.assertFalse(_one_character_out("CXC403", "CSE403"))


class TestTheStudentsOwnId(unittest.TestCase):
    """The university gives a student an address that is their id."""

    def test_the_id_comes_from_the_address(self):
        self.assertEqual(
            _student_id_of("241337037@student.presidency.edu.bd"), STUDENT_ID
        )

    def test_an_address_without_a_number_carries_no_id(self):
        """A member of the staff has an address too, and it is not an id."""

        self.assertEqual(_student_id_of("teacher@presidency.edu.bd"), "")
        self.assertEqual(_student_id_of(""), "")


class TestTheStudentsOwnRow(unittest.TestCase):
    """A sheet holds a row for everybody, and the id says whose row it is."""

    def test_a_row_that_names_the_student_is_their_own(self):
        self.assertTrue(_names_the_student(ROW_AFTER, STUDENT_ID))

    def test_another_students_row_is_not_their_own(self):
        self.assertFalse(_names_the_student(ROW_OTHER, STUDENT_ID))

    def test_a_table_read_badly_is_not_a_row(self):
        """A long line of names and numbers is not a row of anybody's."""

        broken = (
            "CSE403-17 Evaluations\r\nStudent\r\nNo.\r\nId\r\nCT1\r\nCT2\r\n"
            "Best 2\r\nMid Exam\r\nFinal\r\nAttendance\r\nTotal\r\nName\r\n"
            "1\r\n232384038\r\nMd. Shipon\r\n26\r\nNurmoham\r\n"
        )
        self.assertFalse(_names_the_student(broken, STUDENT_ID))


class TestTheRowOfTheSecondCopy(unittest.TestCase):
    """Two copies of the same sheet, and the row of the second one."""

    def _assistant(self) -> GroundedAssistant:
        settings = Settings.from_env()
        settings.refuse_threshold = 0.0
        settings.refuse_min_lexical = 0.0
        retriever = HybridRetriever(self._index(), settings)
        return GroundedAssistant(retriever, DecliningProvider(), settings)

    def _index(self) -> CorpusIndex:
        documents = []
        chunks = []
        for name, body in (
            ("CSE403.17 Marks Until Mid.pdf", ROW_BEFORE),
            ("CSE403.17 marks till mid.pdf", ROW_AFTER),
        ):
            doc_id = name.lower().replace(" ", "-")
            documents.append(
                Document(
                    doc_id=doc_id,
                    title=name,
                    path=f"corpus/manual/documents/{doc_id}.pdf",
                    page_count=1,
                    authority="supplied",
                )
            )
            chunks.append(
                Chunk(
                    chunk_id=f"{doc_id}#0001",
                    doc_id=doc_id,
                    title=name,
                    text=body,
                    ordinal=1,
                    page=1,
                    tokens=content_tokens(body),
                    authority="supplied",
                )
            )
        return CorpusIndex(
            documents=documents, chunks=chunks, embeddings=None, manifest={}
        )

    def _entries(self, assistant: GroundedAssistant):
        """The rows of both copies, as the search would hand them over."""

        from campus_pu.corpus.models import SearchHit

        entries = []
        for position, chunk in enumerate(self._index().chunks):
            entries.append((position, SearchHit(chunk=chunk, score=1.0)))
        return entries

    def test_the_row_that_stops_early_is_left_out(self):
        """The row of the first copy is the row of the second, unfinished."""

        assistant = self._assistant()
        found = assistant._the_student_s_own_row(
            self._entries(assistant), STUDENT_ID
        )
        self.assertIsNotNone(found, "the student's own row was not found at all")
        _, _, block = found
        self.assertEqual(block, ROW_AFTER)
        self.assertIn("Mid Exam: 25", block)

    def test_the_question_is_answered_with_the_mark(self):
        """The end of it: "my marks 403" is answered with the mark."""

        assistant = self._assistant()
        personal = SimpleNamespace(
            sources=[],
            notes=[],
            topics=["results"],
            register=[RegisteredCourse(code="CSE403", semester="Fall-26")],
            register_rows=[],
            student_id=STUDENT_ID,
            personal_question=True,
        )
        answer = assistant.ask("my marks 403", personal=personal)
        self.assertFalse(answer.refused, answer.refusal_reason)
        self.assertIn("Mid Exam: 25", answer.text)
        self.assertNotIn("Md. Arif Hosen", answer.text, "another student's row was quoted")


class TestTheRecordSaysWhereTheGradeIs(unittest.TestCase):
    """The record says where the grade is missing, and that it is not there yet."""

    def _resolver(self):
        from campus_pu.personal import PersonalResolver

        return PersonalResolver(account_store=None, user=None)

    def _register(self):
        """The register, as the SIMS rows that hold it."""

        return [
            SimpleNamespace(
                label="No.: 1; Code: CSE403; Course Title: Web Technologies; "
                "Section: 17; Credit: 3.00; Semester: Fall-26"
            )
        ]

    def test_the_grade_is_not_there_yet(self):
        """A course of the running semester has no grade -- and says so."""

        passage = self._resolver()._results_passage([], "my marks 403", self._register())
        self.assertIn("holds no grade for CSE403 yet", passage)
        self.assertIn("Fall-26", passage)

    def test_the_reason_is_given(self):
        """The record says why the grade is not in it: a sheet comes first."""

        passage = self._resolver()._results_passage([], "my marks 403", self._register())
        self.assertIn("sheet", passage)


class TestTheRowIsThePassage(unittest.TestCase):
    """The student's own row is the passage the model reads, and it is read first."""

    def _assistant(self) -> GroundedAssistant:
        settings = Settings.from_env()
        settings.refuse_threshold = 0.0
        settings.refuse_min_lexical = 0.0
        retriever = HybridRetriever(self._index(), settings)
        return GroundedAssistant(retriever, DecliningProvider(), settings)

    def _index(self) -> CorpusIndex:
        documents = []
        chunks = []
        for name, body in (
            ("CSE403.17 Marks Until Mid.pdf", ROW_BEFORE),
            ("CSE403.17 marks till mid.pdf", ROW_AFTER),
        ):
            doc_id = name.lower().replace(" ", "-")
            documents.append(
                Document(
                    doc_id=doc_id,
                    title=name,
                    path=f"corpus/manual/documents/{doc_id}.pdf",
                    page_count=1,
                    authority="supplied",
                )
            )
            chunks.append(
                Chunk(
                    chunk_id=f"{doc_id}#0001",
                    doc_id=doc_id,
                    title=name,
                    text=body,
                    ordinal=1,
                    page=1,
                    tokens=content_tokens(body),
                    authority="supplied",
                )
            )
        return CorpusIndex(
            documents=documents, chunks=chunks, embeddings=None, manifest={}
        )

    def _personal(self):
        return SimpleNamespace(
            sources=[],
            notes=[],
            topics=["results"],
            register=[RegisteredCourse(code="CSE403", semester="Fall-26")],
            register_rows=[],
            student_id=STUDENT_ID,
            personal_question=True,
        )

    def test_the_course_is_named(self):
        """The bare number is read as the course of the running semester."""

        prepared = self._assistant()._prepare("my marks 403", personal=self._personal())
        self.assertEqual(prepared.named_course, "CSE403")

    def test_only_the_passage_with_the_row_is_shown(self):
        """The sheet holds a row for everybody; the question is about one."""

        prepared = self._assistant()._prepare("my marks 403", personal=self._personal())
        self.assertEqual(len(prepared.hits), 1)
        self.assertIn("Mid Exam: 25", prepared.hits[0].chunk.text)
        self.assertIn("241337037", prepared.hits[0].chunk.text)

    def test_the_answer_is_the_row_with_the_mark(self):
        """The end of it: the mark is in the answer, and nobody else's row."""

        answer = self._assistant().ask("my marks 403", personal=self._personal())
        self.assertFalse(answer.refused, answer.refusal_reason)
        self.assertIn("Mid Exam: 25", answer.text)
        self.assertNotIn("Md. Arif Hosen", answer.text, "another student's row was quoted")


class TestTheBridgeTakesTheHistory(unittest.TestCase):
    """The phone's history holds files that the live feed never carried."""

    def _bridge(self) -> str:
        from pathlib import Path

        return (
            Path(__file__).resolve().parents[1]
            / "campus_pu"
            / "whatsapp_bridge"
            / "bridge.js"
        ).read_text(encoding="utf-8")

    def test_the_bridge_listens_for_the_history(self):
        """The history is its own event, and the bridge has to listen for it."""

        self.assertIn('sock.ev.on("messaging-history.set"', self._bridge())

    def test_the_bridge_asks_for_the_history(self):
        self.assertIn("syncFullHistory: true", self._bridge())

    def test_the_whole_archive_is_not_asked_for(self):
        """The library's own guard is kept: the recent history, not the whole one.

        The recent history carries this semester's files -- the marks
        sheets, the notices, the schedules.  The whole archive is another
        1.6 GB of a phone's past, and turning the library's guard off
        would ask for all of it.
        """

        self.assertNotIn("shouldSyncHistoryMessage", self._bridge())


if __name__ == "__main__":
    unittest.main()
