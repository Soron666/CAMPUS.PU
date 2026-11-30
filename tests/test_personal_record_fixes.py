"""The student's own record: the right pages, the right words, the right
refusal.

These are the fixes for three questions that a student typed and the
assistant refused:

* "last semester result" -- the page that holds it ("Completed Courses")
  was never read, because the connector looked for a menu link called
  "result" and this SIMS calls it "Completed Courses".
* "what are my completed cources" -- "cources" is not "course", so no
  topic was found, so SIMS was never asked.
* "how much is my semester fee due" -- the link that matched was a PDF
  notice about paying by bank transfer, and a PDF read as a page gives
  back the first bytes of the file.
"""

from __future__ import annotations

import unittest

import numpy as np

from campus_pu.config import Settings
from campus_pu.corpus.models import Chunk, Document
from campus_pu.corpus.store import CorpusIndex
from campus_pu.grounding.answerer import GroundedAssistant
from campus_pu.integrations import sims as sims_api
from campus_pu.llm.provider import LLMProvider, LLMResult
from campus_pu.personal import (
    RECORD_TOPICS,
    PersonalContext,
    PersonalSource,
    _is_personal,
    detect_topics,
)
from campus_pu.retrieval.hybrid import HybridRetriever
from campus_pu.textproc import content_tokens

#: The menu this SIMS actually shows the student, read off their own
#: student area.
SIMS_MENU = [
    ("/students/profile", "Profile"),
    ("/students/bankSlips", "Bank Slips"),
    ("/students/semesterTransactions", "Semester Statement"),
    ("/students/registeredCourses", "Registered Courses"),
    ("/students/completedCourses", "Completed Courses"),
    ("/students/classSchedule", "Class Schedule"),
    ("/students/examSchedule", "Exam Schedule"),
    ("/students/examAdmitCard", "Exam Admit Card"),
    ("/students/relatedTeachers", "Related Teachers"),
    ("/users/logout", "Logout"),
    ("/users/createEmailAccount", "Create My Presidency Email Account!"),
    (
        "/uploads/BRAC_Bank_Payment_System.pdf",
        "BRAC Bank Payment Information - Click for Details",
    ),
]

BASE = "http://sims.example.edu.bd"


class TestSectionDiscovery(unittest.TestCase):
    """The student's own menu decides which page answers what."""

    def setUp(self):
        self.found = sims_api.discover_pages(SIMS_MENU, BASE, "/students")

    def test_the_completed_courses_page_is_the_results(self):
        self.assertEqual(
            self.found.get("results"), BASE + "/students/completedCourses"
        )

    def test_the_registered_courses_page_is_the_courses(self):
        self.assertEqual(
            self.found.get("courses"), BASE + "/students/registeredCourses"
        )

    def test_the_semester_statement_is_the_fees(self):
        self.assertEqual(
            self.found.get("fees"), BASE + "/students/semesterTransactions"
        )

    def test_the_schedule_and_the_exam_are_found(self):
        self.assertEqual(self.found.get("schedule"), BASE + "/students/classSchedule")
        self.assertEqual(self.found.get("exam"), BASE + "/students/examSchedule")

    def test_the_profile_is_found(self):
        self.assertEqual(self.found.get("profile"), BASE + "/students/profile")

    def test_a_pdf_notice_is_never_a_section(self):
        """The notice about paying by bank transfer is not the fees.

        It used to be: the word "payment" matched it, and the facts that
        came out of it were the first bytes of a PDF file.
        """

        self.assertNotIn(BASE + "/uploads/BRAC_Bank_Payment_System.pdf",
                         self.found.values())
        self.assertNotEqual(self.found.get("fees"), BASE + "/uploads/BRAC_Bank_Payment_System.pdf")

    def test_an_account_setting_is_never_a_section(self):
        self.assertNotIn(BASE + "/users/createEmailAccount", self.found.values())

    def test_a_link_to_another_host_is_never_a_section(self):
        found = sims_api.discover_pages(
            [("https://www.pu.edu.bd/results", "Results")], BASE, "/students"
        )
        self.assertEqual(found, {})

    def test_a_document_is_recognised_as_a_document(self):
        self.assertTrue(sims_api.is_document_link(BASE + "/uploads/x.pdf"))
        self.assertFalse(sims_api.is_document_link(BASE + "/students/profile"))


class TestTheGroupedTable(unittest.TestCase):
    """SIMS prints the courses under one heading per semester."""

    TABLE = (
        "<table>"
        "<tr><th>Course</th><th>Title</th><th>Section</th><th>Credit</th><th>Grade</th></tr>"
        '<tr class="rp_subtotal"><td class="rp_group_title" colspan="5">Spring-24</td></tr>'
        "<tr><td>CSE107</td><td>Introduction to Computer Science</td><td>15</td>"
        "<td>3.00</td><td>A</td></tr>"
        '<tr class="rp_subtotal"><td class="rp_group_title" colspan="5">Fall-24</td></tr>'
        "<tr><td>CSE211</td><td>Data Structures and Algorithms</td><td>17</td>"
        "<td>3.00</td><td>A+</td></tr>"
        "</table>"
    )

    def test_the_semester_is_written_once_per_row(self):
        rows = sims_api.grouped_table_rows(self.TABLE)
        self.assertEqual(len(rows), 2)
        self.assertTrue(rows[0].startswith("Spring-24 -- "), rows[0])
        self.assertIn("Course: CSE107", rows[0])
        self.assertIn("Grade: A", rows[0])

    def test_the_semester_is_not_repeated_on_every_cell(self):
        """It used to be: "(Spring-24)" five times in one row."""

        row = sims_api.grouped_table_rows(self.TABLE)[0]
        self.assertEqual(row.count("Spring-24"), 1, row)

    def test_the_facts_of_a_grouped_table_keep_the_group(self):
        facts = sims_api.facts_from_page(self.TABLE, "results")
        self.assertEqual(len(facts), 2)
        self.assertTrue(facts[0].label.startswith("Spring-24 -- "), facts[0].label)
        self.assertEqual(facts[0].section, "results")


class TestTheMenuIsNotTheRecord(unittest.TestCase):
    """A page with no table holds no data.

    SIMS renders the exam page as the menu -- "Exam Schedule", "Exam
    Admit Card" -- with no rows at all.  Read as the record, the menu
    said the student has an exam, so the answerer took it as the record
    holding an exam, and the model was asked for the invigilator of an
    exam the record does not have -- and answered with a teacher out of
    the faculty list.

    A page that holds only the menu holds nothing, and a question about
    the student's exam is refused rather than answered from the
    university's faculty list.
    """

    MENU_PAGE = """
    <html><body>
    <div class="student-area">Student Area &raquo; Presidency University</div>
    <div>Welcome, Md.Ragib Shriyer Soron! Inbox( 0 ) Settings Logout</div>
    <ul>
      <li><a href="/students/profile">Profile</a></li>
      <li><a href="/students/examSchedule">Exam Schedule</a></li>
      <li><a href="/students/examAdmitCard">Exam Admit Card</a></li>
      <li><a href="/students/classSchedule">Class Schedule</a></li>
    </ul>
    <div>Home</div>
    </body></html>
    """

    def test_a_page_of_the_menu_holds_no_facts(self):
        facts = sims_api.facts_from_page(self.MENU_PAGE, "exam")
        self.assertEqual(facts, [], [fact.label for fact in facts])

    def test_a_line_with_the_student_id_is_still_a_fact(self):
        """The fallback is not thrown away: it is made strict."""

        page = "<html><body><p>241337037</p></body></html>"
        facts = sims_api.facts_from_page(page, "profile", source="241337037")
        self.assertEqual(len(facts), 1)
        self.assertIn("241337037", facts[0].label)

    def test_a_labelled_line_is_still_a_fact(self):
        page = "<html><body><p>Student ID: 241337037</p></body></html>"
        facts = sims_api.facts_from_page(page, "profile", source="241337037")
        self.assertEqual(len(facts), 1)
        self.assertIn("241337037", facts[0].label)


class TestASpellingIsNotADifferentQuestion(unittest.TestCase):
    """Students type "semister" and "cources"."""

    def test_a_misspelled_course_is_still_a_course(self):
        self.assertIn("courses", detect_topics("what are my completed cources"))

    def test_a_misspelled_semester_is_still_a_semester(self):
        self.assertIn("results", detect_topics("last semister result"))
        self.assertIn("fees", detect_topics("how much is my semister fee is due"))

    def test_a_misspelled_fee_question_is_still_a_fee_question(self):
        self.assertIn("fees", detect_topics("how much is my semister fee is due"))

    def test_a_spelled_question_still_works(self):
        self.assertIn("results", detect_topics("what are my results"))
        self.assertIn("fees", detect_topics("how much fee is due"))

    def test_a_short_word_is_not_matched_by_accident(self):
        """Fuzzy matching has to stay tight.

        "cat" is one letter away from "cgpa" and two from "credit"; a
        student asking about a cat is not asking about their record.
        """

        self.assertEqual(detect_topics("what about the cat"), [])

    def test_the_question_is_still_personal(self):
        self.assertTrue(_is_personal("what are my completed cources"))
        self.assertTrue(_is_personal("how much is my semister fee is due"))


class TestAPersonalRefusalIsNotACorpusRefusal(unittest.TestCase):
    """A question about your own record must not blame the corpus."""

    def test_the_personal_refusal_says_so(self):
        from campus_pu.llm.prompts import PERSONAL_REFUSAL_TEXT, REFUSAL_TEXT

        self.assertIn("your own record", PERSONAL_REFUSAL_TEXT)
        self.assertNotIn("Controller's Office", PERSONAL_REFUSAL_TEXT)
        self.assertIn("Controller's Office", REFUSAL_TEXT)

    def test_the_corpus_refusal_is_unchanged(self):
        from campus_pu.llm.prompts import REFUSAL_TEXT

        self.assertIn("Presidency University documents", REFUSAL_TEXT)


class TestADocumentIsNotAPage(unittest.TestCase):
    def test_a_pdf_body_is_a_document(self):
        self.assertTrue(sims_api.looks_like_document("%PDF-1.3\n%âãÏÓ\n"))

    def test_a_page_is_not_a_document(self):
        self.assertFalse(sims_api.looks_like_document("<html><body>Hi</body></html>"))


class TestASignedOutPersonalQuestion(unittest.TestCase):
    """Signed out, the answer is to sign in -- not to phone an office."""

    def test_the_refusal_asks_the_student_to_sign_in(self):
        from campus_pu.grounding.answerer import GroundedAssistant
        from campus_pu.llm.prompts import SIGNED_OUT_REFUSAL_TEXT

        class Prepared:
            signed_out = True
            personal_question = True

        assistant = object.__new__(GroundedAssistant)
        self.assertEqual(assistant._refusal_text(Prepared()), SIGNED_OUT_REFUSAL_TEXT)

    def test_a_signed_in_personal_question_is_not_the_signed_out_one(self):
        from campus_pu.grounding.answerer import GroundedAssistant
        from campus_pu.llm.prompts import PERSONAL_REFUSAL_TEXT

        class Prepared:
            signed_out = False
            personal_question = True

        assistant = object.__new__(GroundedAssistant)
        self.assertEqual(assistant._refusal_text(Prepared()), PERSONAL_REFUSAL_TEXT)

    def test_a_university_question_still_uses_the_corpus_refusal(self):
        from campus_pu.grounding.answerer import GroundedAssistant
        from campus_pu.llm.prompts import REFUSAL_TEXT

        class Prepared:
            signed_out = False
            personal_question = False

        assistant = object.__new__(GroundedAssistant)
        self.assertEqual(assistant._refusal_text(Prepared()), REFUSAL_TEXT)


class TestARecordQuestionNeedsTheRecord(unittest.TestCase):
    """The corpus cannot answer "how much do I owe"."""

    def _assistant(self, provider) -> GroundedAssistant:
        settings = Settings.from_env()
        settings.refuse_threshold = 0.0
        settings.refuse_min_lexical = 0.0
        body = (
            "Bring your HSC certificate and your transcripts to admission. "
            "The tuition fee is 500 BDT per credit."
        )
        chunk = Chunk(
            chunk_id="doc-1#0000",
            doc_id="doc-1",
            title="Fees",
            text=body,
            ordinal=0,
            page=1,
            section="Fees",
            tokens=content_tokens(body),
        )
        document = Document(doc_id="doc-1", title="Fees", path="x", page_count=1)
        index = CorpusIndex(
            documents=[document],
            chunks=[chunk],
            embeddings=np.zeros((1, 384), dtype=np.float32),
            manifest={"embedding_backend": "hash", "embedding_model": "hash-384"},
        )
        return GroundedAssistant(HybridRetriever(index, settings), provider, settings)

    def _context(self, topics, record_question: bool) -> PersonalContext:
        context = PersonalContext()
        context.personal_question = True
        context.topics = list(topics)
        context.personal_record_question = record_question
        return context

    def test_a_dues_question_is_a_record_question(self):
        question = "how much is my semester fee due"
        self.assertTrue(_is_personal(question))
        self.assertTrue(set(detect_topics(question)) & RECORD_TOPICS)

    def test_a_public_question_that_says_i_is_not_a_record_question(self):
        """It says "I" and it is a public question."""

        question = "what do I need to bring to admission?"
        self.assertTrue(_is_personal(question))
        self.assertFalse(set(detect_topics(question)) & RECORD_TOPICS)

    def test_a_record_question_without_the_record_is_refused(self):
        class Provider(LLMProvider):
            name = "counting"

            def __init__(self):
                super().__init__("counting-1")
                self.prompts = []

            def generate(self, prompt, *, system="", temperature=0.1, max_tokens=900):
                self.prompts.append(prompt)
                return LLMResult(
                    text="The fee is 500 per credit.", ok=True,
                    provider=self.name, model=self.model,
                )

        provider = Provider()
        assistant = self._assistant(provider)
        answer = assistant.ask(
            "how much is my semester fee due",
            personal=self._context(["fees"], True),
        )
        self.assertTrue(answer.refused)
        self.assertIn("your own record", answer.text)
        self.assertIn("your own record", answer.refusal_reason)
        self.assertNotIn("corpus", answer.refusal_reason.lower())
        self.assertEqual(provider.prompts, [], "the model must not be asked")

    def test_a_record_question_the_record_can_answer_is_not_refused(self):
        """The record holding the answer is the answer.

        The gate refuses a record question when the record holds
        nothing.  Refusing "what are my results" while the results are
        sitting in the record would be the gate refusing the very thing
        it exists to protect.
        """

        class Provider(LLMProvider):
            name = "counting"

            def __init__(self):
                super().__init__("counting-1")
                self.prompts = []

            def generate(self, prompt, *, system="", temperature=0.1, max_tokens=900):
                self.prompts.append(prompt)
                return LLMResult(
                    text="Your semester dues are 6,000 Taka.", ok=True,
                    provider=self.name, model=self.model,
                )

        provider = Provider()
        assistant = self._assistant(provider)
        context = self._context(["fees"], True)
        context.sources.append(
            PersonalSource(
                label="P1",
                title="Your SIMS record: fees",
                text="Account Balance: 6000 BDT",
                origin="SIMS",
                account="241337037",
            )
        )
        answer = assistant.ask(
            "how much is my semester fee due",
            personal=context,
        )
        self.assertFalse(answer.refused, answer.text)
        self.assertEqual(len(provider.prompts), 1)

    def test_a_public_question_still_reaches_the_corpus(self):
        class Provider(LLMProvider):
            name = "counting"

            def __init__(self):
                super().__init__("counting-1")
                self.prompts = []

            def generate(self, prompt, *, system="", temperature=0.1, max_tokens=900):
                self.prompts.append(prompt)
                return LLMResult(
                    text="Bring your HSC certificate and transcripts.", ok=True,
                    provider=self.name, model=self.model,
                )

        provider = Provider()
        assistant = self._assistant(provider)
        answer = assistant.ask(
            "what do I need to bring to admission?",
            personal=self._context([], False),
        )
        self.assertFalse(answer.refused)
        self.assertEqual(len(provider.prompts), 1)


if __name__ == "__main__":
    unittest.main()
