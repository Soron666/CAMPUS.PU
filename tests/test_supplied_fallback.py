"""A document the student uploaded is quoted, not refused.

The student hands the assistant a PDF of their exam routine and asks a
question about one of their courses.  The model reads the passage and
says the sources do not answer the question -- which happens, because a
model asked about "my EEE311 lab exam" is looking for a sentence and
the passage is a table of rows.

The refusal that follows is worse than wrong.  "I could not find that
in the Presidency University documents I have" is false: the document
is in the student's own hands, and the row that answers the question is
sitting in it.

So the row is quoted instead.  Nothing is inferred: the words in the
answer are the words in the file.

The gate that lets the question reach the model is covered here too,
because it is the same question: the evidence the model is shown is the
document's name and the passage, so the gate has to judge both.
"""

from __future__ import annotations

import unittest

from campus_pu.config import Settings
from campus_pu.corpus.models import Chunk, Document
from campus_pu.corpus.store import CorpusIndex
from campus_pu.grounding.answerer import GroundedAssistant
from campus_pu.llm.provider import LLMProvider, LLMResult
from campus_pu.retrieval.hybrid import HybridRetriever, coverage_ratio
from campus_pu.textproc import content_tokens

DECLINE = "I could not find that in the Presidency University documents I have."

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


class DecliningProvider(LLMProvider):
    """A model that reads the passage and declines to answer."""

    name = "declining"

    def __init__(self, text: str = DECLINE):
        super().__init__("declining-1")
        self.text = text

    def generate(self, prompt, *, system="", temperature=0.1, max_tokens=900):
        return LLMResult(text=self.text, ok=True, provider=self.name, model=self.model)


def _index(authority: str = "supplied") -> CorpusIndex:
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
        authority=authority,
    )
    document = Document(
        doc_id="lab",
        title="LAB Exam routine",
        path="corpus/manual/documents/lab-exam-routine.pdf",
        page_count=1,
        authority=authority,
    )
    return CorpusIndex(
        documents=[document], chunks=[chunk], embeddings=None, manifest={}
    )


class TestSuppliedFallback(unittest.TestCase):
    def _assistant(self, authority: str = "supplied") -> GroundedAssistant:
        settings = Settings.from_env()
        settings.refuse_threshold = 0.0
        settings.refuse_min_lexical = 0.0
        retriever = HybridRetriever(_index(authority), settings)
        return GroundedAssistant(retriever, DecliningProvider(), settings)

    def test_the_row_is_quoted_when_the_model_declines(self):
        answer = self._assistant().ask(QUESTION)

        self.assertFalse(answer.refused, answer.refusal_reason)
        self.assertIn("EEE311", answer.text)
        self.assertIn("2:15 PM - 3:45 PM", answer.text)
        self.assertIn("LAB Exam routine", answer.text)
        self.assertEqual(answer.provider, "extractive")

    def test_only_the_row_that_matches_the_question_is_quoted(self):
        answer = self._assistant().ask(QUESTION)

        self.assertNotIn("EEE312", answer.text)

    def test_the_quote_carries_a_citation(self):
        answer = self._assistant().ask(QUESTION)

        self.assertIsNotNone(answer.citations)
        self.assertGreaterEqual(answer.citations.total, 1)
        self.assertEqual(answer.citations.invalid_labels, [])
        self.assertGreaterEqual(answer.citations.accuracy, 1.0)

    def test_an_official_document_is_still_refused(self):
        """The model's judgement about an official document stands."""

        answer = self._assistant("official").ask(QUESTION)

        self.assertTrue(answer.refused)

    def test_a_passage_without_the_words_of_the_question_is_not_quoted(self):
        """A passage that is only nearby is not an answer."""

        answer = self._assistant().ask("what is the tuition fee for CSE?")

        self.assertTrue(answer.refused)
        self.assertNotIn("EEE311", answer.text)

    def test_the_question_reaches_the_model_at_all(self):
        """The gate has to let this question through to be answered.

        The words "lab" and "exam" are in the name of the document, not
        in every row of it, so the gate has to read the name.
        """

        answer = self._assistant().ask(QUESTION)

        self.assertFalse(answer.refused)

    def test_a_question_that_names_the_document_is_answered_with_the_document(self):
        """"My lab exam routine" wants the routine, not its heading.

        The heading of the page says what the document is; the rows
        under it are the routine.  The passage with the most in it is
        the one to quote.
        """

        heading = (
            "Presidency University\nLAB. FINAL Examination Schedule (Fall 2026)\n"
            "EEE Weekend"
        )
        rows = "\n\n".join(
            f"SL: {number}; Course Code: CSE20{number}; Time: 8:00 AM"
            for number in range(1, 5)
        )

        class BigChunk:
            class chunk:  # noqa: N801
                doc_id = "lab"
                title = "LAB Exam routine"
                section = "Table 1"
                text = rows
                authority = "supplied"

            score = 1.0
            lexical_score = 1.0
            dense_score = 1.0

        class HeadingChunk:
            class chunk:  # noqa: N801
                doc_id = "lab"
                title = "LAB Exam routine"
                section = ""
                text = heading
                authority = "supplied"

            score = 0.9
            lexical_score = 0.9
            dense_score = 0.9

        settings = Settings.from_env()
        settings.refuse_threshold = 0.0
        settings.refuse_min_lexical = 0.0
        index = _index("supplied")
        index.chunks[0].text = rows
        retriever = HybridRetriever(index, settings)
        assistant = GroundedAssistant(retriever, DecliningProvider(), settings)

        answer = assistant.ask("my lab exam routine")

        self.assertFalse(answer.refused, answer.refusal_reason)
        self.assertIn("CSE201", answer.text)
        self.assertNotIn("Presidency University", answer.text)

    def test_a_word_inside_another_word_is_not_a_match(self):
        """"Examination Schedule" has not answered a question about an exam.

        The question names something the document's name does not
        ("CSE322"), so it is not a reference to the document, and the
        heading has to be judged on its own words.
        """

        class Record:
            sources: list = []
            notes: list = []
            personal_question = True
            personal_record_question = True
            signed_out = False

        settings = Settings.from_env()
        settings.refuse_threshold = 0.0
        settings.refuse_min_lexical = 0.0
        index = _index("supplied")
        index.chunks[0].text = (
            "Presidency University\nLAB. FINAL Examination Schedule (Fall 2026)\n"
            "EEE Weekend"
        )
        retriever = HybridRetriever(index, settings)
        assistant = GroundedAssistant(retriever, DecliningProvider(), settings)

        answer = assistant.ask("when is the CSE322 lab exam?", personal=Record())

        self.assertTrue(answer.refused, answer.text)
        self.assertNotIn("Examination Schedule", answer.text)

    def test_a_question_about_the_students_own_record_is_answered_from_their_document(self):
        """A signed-in student's own routine is part of their own record.

        "When is my EEE311 lab exam?" is a question about the student,
        and the record the office holds does not say.  The routine the
        student uploaded does, and refusing it with "that is not in your
        record" would be false.
        """

        class Record:
            sources: list = []
            notes: list = []
            personal_question = True
            personal_record_question = True
            signed_out = False

        answer = self._assistant().ask(QUESTION, personal=Record())

        self.assertFalse(answer.refused, answer.refusal_reason)
        self.assertIn("EEE311", answer.text)

    def test_a_question_the_record_and_the_document_both_lack_is_still_refused(self):
        class Record:
            sources: list = []
            notes: list = []
            personal_question = True
            personal_record_question = True
            signed_out = False

        answer = self._assistant().ask(
            "how much do I owe in hostel dues?", personal=Record()
        )

        self.assertTrue(answer.refused)
        self.assertNotIn("EEE311", answer.text)


class TestTitleCountsTowardsTheCoverage(unittest.TestCase):
    def test_the_title_is_part_of_the_evidence(self):
        class Hit:
            class chunk:  # noqa: N801 - a stand-in, not a class to name
                title = "LAB Exam routine"
                section = "Table 1"
                text = (
                    "SL: 1; Date: 19 January 27 Tuesday; Course Code: EEE311; "
                    "Section: 16; Time: 2:15 PM - 3:45 PM; Room: 404"
                )
                authority = "supplied"

            score = 1.0
            lexical_score = 1.0
            dense_score = 1.0

        ratio = coverage_ratio(["eee308", "lab", "exam"], [Hit()])
        self.assertGreaterEqual(ratio, 0.65)

    def test_a_name_that_shares_one_word_with_the_question_is_not_evidence(self):
        """A document called "LAB Exam routine" is not the exam centre."""

        class Hit:
            class chunk:  # noqa: N801
                title = "LAB Exam routine"
                section = "Table 1"
                text = (
                    "SL: 1; Date: 19 January 27 Tuesday; Course Code: EEE311; "
                    "Section: 16; Time: 2:15 PM - 3:45 PM; Room: 404"
                )
                authority = "supplied"

            score = 1.0
            lexical_score = 1.0
            dense_score = 1.0

        ratio = coverage_ratio(
            ["exam", "centre", "cse", "semester", "final"], [Hit()]
        )
        self.assertLess(ratio, 0.65)

    def test_the_name_of_an_official_document_is_not_evidence(self):
        """The corpus chooses the name of its own documents; it is a label."""

        class Hit:
            class chunk:  # noqa: N801
                title = "LAB Exam routine"
                section = "Table 1"
                text = (
                    "SL: 1; Date: 19 January 27 Tuesday; Course Code: EEE311; "
                    "Section: 16; Time: 2:15 PM - 3:45 PM; Room: 404"
                )
                authority = "official"

            score = 1.0
            lexical_score = 1.0
            dense_score = 1.0

        ratio = coverage_ratio(["lab", "exam", "routin"], [Hit()])
        self.assertLess(ratio, 0.65)

    def test_a_question_the_document_does_not_cover_is_still_refused(self):
        class Hit:
            class chunk:  # noqa: N801
                title = "LAB Exam routine"
                section = "Table 1"
                text = "SL: 1; Course Code: EEE311; Time: 2:15 PM - 3:45 PM"
                authority = "supplied"

            score = 1.0
            lexical_score = 1.0
            dense_score = 1.0

        ratio = coverage_ratio(["hostel", "rent", "deposit"], [Hit()])
        self.assertLess(ratio, 0.65)


class TestTheDocumentHasToHoldTheQuestion(unittest.TestCase):
    """A row that carries one word of the question is not an answer.

    The LAB routine carries "examination" in its title, and the title
    carries it in the *name* of the document too.  A student who asks
    "how much is the exam fee?" and gets the LAB routine quoted back at
    them has been given a non-answer dressed as an answer.
    """

    def _assistant(self) -> GroundedAssistant:
        settings = Settings.from_env()
        settings.refuse_threshold = 0.0
        settings.refuse_min_lexical = 0.0
        retriever = HybridRetriever(_index(), settings)
        return GroundedAssistant(retriever, DecliningProvider(), settings)

    def test_the_document_must_cover_the_question(self):
        assistant = self._assistant()
        prepared = assistant._prepare("how much is the hostel fee?")
        found = assistant._supplied_passage(prepared)
        self.assertIsNone(found)

    def test_the_row_of_the_course_is_still_quoted(self):
        """The rule does not cost the working case."""

        assistant = self._assistant()
        prepared = assistant._prepare(QUESTION)
        found = assistant._supplied_passage(prepared)
        self.assertIsNotNone(found)
        self.assertIn("EEE311", " ".join(found[2]))


class TestARowThatIsNotTheStudents(unittest.TestCase):
    """A quoted row has to say that it is not the student's.

    The EEE lab routine is not the routine of a CSE student.  A quoted
    time and room without that warning reads as though it were their
    own exam.
    """

    def _assistant(self) -> GroundedAssistant:
        settings = Settings.from_env()
        settings.refuse_threshold = 0.0
        settings.refuse_min_lexical = 0.0
        retriever = HybridRetriever(_index(), settings)
        return GroundedAssistant(retriever, DecliningProvider(), settings)

    def _prepared_with_a_register(self, assistant: GroundedAssistant):
        from campus_pu.personal import RegisteredCourse

        prepared = assistant._prepare(QUESTION)
        prepared.not_theirs = {"LAB Exam routine"}
        prepared.register_codes = ["CSE401", "CSE403"]
        return prepared

    def test_the_warning_is_added_to_the_quote(self):
        assistant = self._assistant()
        prepared = self._prepared_with_a_register(assistant)
        answer = assistant._supplied_fallback(prepared)
        self.assertIsNotNone(answer)
        self.assertIn("not yours", answer.text)
        self.assertIn("CSE401", answer.text)

    def test_a_document_that_is_the_students_gets_no_warning(self):
        assistant = self._assistant()
        prepared = assistant._prepare(QUESTION)
        answer = assistant._supplied_fallback(prepared)
        self.assertIsNotNone(answer)
        self.assertNotIn("not yours", answer.text)


class TestTheRecordWhenTheModelFails(unittest.TestCase):
    """A backend failure is not the student's fault.

    The free tier of the model runs out, and an empty answer tells the
    student nothing.  Their own schedule, quoted, is an answer.
    """

    class FailingProvider(LLMProvider):
        name = "failing"

        def generate(self, prompt, *, system="", temperature=0.1, max_tokens=900):
            return LLMResult(text="", ok=False, provider=self.name, error="quota")

    def test_the_record_is_quoted_when_the_backend_fails(self):
        from campus_pu.personal import PersonalContext, PersonalSource

        settings = Settings.from_env()
        settings.refuse_threshold = 0.0
        settings.refuse_min_lexical = 0.0
        retriever = HybridRetriever(_index(), settings)
        assistant = GroundedAssistant(retriever, self.FailingProvider(), settings)

        context = PersonalContext()
        context.personal_question = True
        context.sources = [
            PersonalSource(
                label="P1",
                title="Your SIMS record: schedule",
                text="CSE403, section 17, Friday 15:50-17:30, Room 219",
                origin="SIMS",
            )
        ]
        answer = assistant.ask("my class schedule", personal=context)
        self.assertFalse(answer.refused, answer.refusal_reason)
        self.assertIn("CSE403", answer.text)
        # The reason the backend failed is not a warning about the
        # sources: it is kept apart, so that the interface can say it
        # under its own heading.
        self.assertIn("backend failed", " ".join(answer.backend_notes))
        self.assertNotIn("backend failed", " ".join(answer.warnings))


class TestTheStudentsOwnRowsComeFirst(unittest.TestCase):
    """A schedule holds a row for every course in the programme.

    The student asked for the schedule -- "theory final", "my exam
    routine" -- and the answer was the *first* rows of the document,
    which belong to other students: another course, another date, another
    room, another teacher.  The rows the register says are the
    student's come first.
    """

    def _assistant(self) -> GroundedAssistant:
        settings = Settings.from_env()
        settings.refuse_threshold = 0.0
        settings.refuse_min_lexical = 0.0
        retriever = HybridRetriever(_index(), settings)
        return GroundedAssistant(retriever, DecliningProvider(), settings)

    def _personal(self):
        from campus_pu.personal import PersonalContext, RegisteredCourse

        context = PersonalContext()
        context.personal_question = True
        context.register = [RegisteredCourse(code="EEE312", section="15")]
        return context

    def test_the_students_own_row_is_quoted_first(self):
        assistant = self._assistant()
        prepared = assistant._prepare(
            "my exam routine", personal=self._personal()
        )
        found = assistant._supplied_passage(prepared)

        self.assertIsNotNone(found)
        quoted = " ".join(found[2])
        self.assertIn("EEE312", quoted)
        self.assertNotIn("EEE311", quoted)


class TestTheOtherInstitutionRefusal(unittest.TestCase):
    """A question that names another institution is answered honestly.

    "How does the grading system work at MIT?" was answered with the
    student's own CSE401 document quoted back at them: the question's
    few content words matched the document's rows by chance, and the
    extractive fallback quoted the document at it.  The honest answer
    says what this assistant is for.
    """

    def _assistant(self) -> GroundedAssistant:
        settings = Settings.from_env()
        settings.refuse_threshold = 0.99
        settings.refuse_min_lexical = 0.0
        retriever = HybridRetriever(_index(), settings)
        return GroundedAssistant(retriever, DecliningProvider(), settings)

    def test_another_institution_is_named_and_ours_is_not(self):
        from campus_pu import scope

        self.assertTrue(
            scope.names_another_institution(
                "how does the grading system work at MIT"
            )
        )
        self.assertTrue(
            scope.names_another_institution(
                "What does Harvard University charge for tuition?"
            )
        )
        self.assertFalse(
            scope.names_another_institution(
                "what is the tuition fee for the BSc in CSE programme"
            )
        )
        self.assertFalse(scope.names_another_institution("my exam routine"))
        self.assertFalse(
            scope.names_another_institution(
                "Presidency University admission requirements"
            )
        )

    def test_the_refusal_says_what_this_assistant_is_for(self):
        assistant = self._assistant()
        prepared = assistant._prepare(
            "how does the grading system work at MIT"
        )
        self.assertTrue(prepared.other_institution)
        answer = assistant._refusal(prepared)
        self.assertTrue(answer.refused)
        self.assertIn("another institution", answer.text)
        self.assertEqual(answer.sources, [])

    def test_the_supplied_fallback_does_not_quote_for_it(self):
        settings = Settings.from_env()
        settings.refuse_threshold = 0.0
        settings.refuse_min_lexical = 0.0
        retriever = HybridRetriever(_index(), settings)
        assistant = GroundedAssistant(retriever, DecliningProvider(), settings)
        prepared = assistant._prepare(
            "how does the grading system work at MIT"
        )
        self.assertIsNone(assistant._supplied_fallback(prepared))


if __name__ == "__main__":
    unittest.main()
