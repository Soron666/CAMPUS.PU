"""What PUPA scraped, and what she remembers of it.

The web is a tool for filling a gap in the university's own documents.  The
page it gives is worth keeping: the student asked once, and the next time
the same question comes the answer should not have to be looked up again,
and the address should be the same one.

What is checked here:

* a note keeps the question it answers, the title of the page and its
  address -- and not the answer, which belongs to the moment it was given;
* the same page is noted once, and the newest note about a page replaces
  the older one;
* a note is found again by the question it answers, and by a reworded
  question, and by nothing else;
* a remembered page is handed to the model as an **external** source, with
  its address, exactly as a page that has just been fetched is;
* the answerer uses the remembered page instead of searching again.
"""

from __future__ import annotations

import unittest

from campus_pu import web_memory


class TestANote(unittest.TestCase):
    """What is kept of a page, and what is not."""

    def test_a_note_keeps_the_question_the_page_answers(self):
        note = web_memory.make(
            "what is the credit fee for CSE322?",
            title="Fee structure",
            url="https://pu.edu.bd/fees",
            source="pu.edu.bd",
            snippet="Per credit fee: 4,700 BDT.",
        )
        self.assertEqual(note["question"], "what is the credit fee for CSE322?")
        self.assertEqual(note["url"], "https://pu.edu.bd/fees")
        self.assertEqual(note["source"], "pu.edu.bd")
        self.assertIn("4,700", note["snippet"])

    def test_the_answer_is_kept_with_the_date_it_was_given(self):
        """The answer is remembered, but never as today's answer.

        A price list, a notice's date and a requirement are all true on
        the day they are read, and a remembered answer must not be given
        out as if it were still true.  So the answer is kept **with the
        date**, and the page is read again when a question needs it.
        """

        note = web_memory.make(
            "what is the credit fee for CSE322?",
            url="https://pu.edu.bd/fees",
            answer="The credit fee is 4,700 BDT.",
        )
        self.assertIn("4,700", note["answer"])
        self.assertTrue(note["at"])
        #: The answer is not part of the passage the model reads: the
        #: page is, and the page can be read again.
        self.assertNotIn("4,700", note["snippet"])

    def test_a_very_long_page_is_cut_down(self):
        note = web_memory.make(
            "a question",
            url="https://example.org/page",
            snippet="word " * 400,
        )
        self.assertLessEqual(len(note["snippet"]), web_memory.SNIPPET_CHARS + 4)


class TestRemembering(unittest.TestCase):
    """The memory of what was looked up."""

    def test_the_newest_note_comes_first(self):
        first = web_memory.make("first question", url="https://a.example/1")
        second = web_memory.make("second question", url="https://a.example/2")
        notes = web_memory.remember(web_memory.remember([], first), second)
        self.assertEqual(notes[0]["url"], "https://a.example/2")
        self.assertEqual(len(notes), 2)

    def test_the_same_page_is_noted_once(self):
        """A page that was remembered is not a page that was read again.

        So the note stays, and so does the date it was read: a note that
        changed its date every time the question was asked would be saying
        it was read today when it was not.
        """

        old = web_memory.make("a question", url="https://a.example/page", snippet="old")
        new = web_memory.make("a question", url="https://a.example/page", snippet="new")
        notes = web_memory.remember([old], new)
        self.assertEqual(len(notes), 1)
        self.assertEqual(notes[0]["snippet"], "old")
        self.assertEqual(notes[0]["at"], old["at"])

    def test_the_memory_has_a_limit(self):
        notes: list[dict] = []
        for index in range(web_memory.NOTE_LIMIT + 10):
            notes = web_memory.remember(
                notes, web_memory.make(f"question {index}", url=f"https://a.example/{index}")
            )
        self.assertEqual(len(notes), web_memory.NOTE_LIMIT)


class TestRecalling(unittest.TestCase):
    """A note is found by the question it answers, and by nothing else."""

    def setUp(self):
        self.note = web_memory.make(
            "what is the credit fee for CSE322?",
            title="Fee structure",
            url="https://pu.edu.bd/fees",
            source="pu.edu.bd",
            snippet="Per credit fee: 4,700 BDT.",
        )
        self.notes = [self.note]

    def test_the_same_question_finds_it(self):
        found = web_memory.recalls(self.notes, "what is the credit fee for CSE322?")
        self.assertEqual(len(found), 1)

    def test_a_reworded_question_finds_it(self):
        found = web_memory.recalls(self.notes, "how much is a credit in CSE322 worth?")
        self.assertEqual(len(found), 1)

    def test_a_different_question_does_not_find_it(self):
        found = web_memory.recalls(self.notes, "when is the CSE322 examination?")
        self.assertEqual(found, [])

    def test_a_note_with_no_question_of_its_own_is_never_found(self):
        note = web_memory.make("", url="https://pu.edu.bd/fees", snippet="something")
        found = web_memory.recalls([note], "what is the credit fee for CSE322?")
        self.assertEqual(found, [])

    def test_one_word_in_common_is_a_coincidence(self):
        note = web_memory.make("holiday notice for the students", url="https://x.example/1")
        found = web_memory.recalls([note], "what is the holiday schedule?")
        self.assertEqual(found, [])


class TestTheNoteAsASource(unittest.TestCase):
    """A remembered page is an external page, with its address."""

    def test_it_becomes_a_web_result(self):
        note = web_memory.make(
            "what is the credit fee for CSE322?",
            title="Fee structure",
            url="https://pu.edu.bd/fees",
            source="pu.edu.bd",
            snippet="Per credit fee: 4,700 BDT.",
        )
        result = web_memory.as_result(note)
        self.assertEqual(result.url, "https://pu.edu.bd/fees")
        self.assertEqual(result.title, "Fee structure")
        self.assertIn("pu.edu.bd", result.as_text())
        self.assertIn("https://pu.edu.bd/fees", result.as_text())

    def test_the_passage_names_the_page_and_its_address(self):
        note = web_memory.make(
            "what is the credit fee for CSE322?",
            title="Fee structure",
            url="https://pu.edu.bd/fees",
            snippet="Per credit fee: 4,700 BDT.",
        )
        text = web_memory.passage([note])
        self.assertIn("Fee structure", text)
        self.assertIn("https://pu.edu.bd/fees", text)


class TestTheAnswererUsesIt(unittest.TestCase):
    """The remembered page is used instead of another search."""

    #: A question about this university that the corpus below cannot
    #: answer -- the corpus is about the library, so the gate does not
    #: open and the web is the one that would be asked.
    QUESTION = "what is the scholarship application deadline for CSE322?"

    def _assistant(self, threshold: float = 0.4):
        from campus_pu.config import Settings
        from campus_pu.grounding.answerer import GroundedAssistant

        settings = Settings.from_env()
        settings.web_search = False
        #: The corpus here is one passage long, so the confidence the
        #: retriever gives it is small.  The threshold is lowered so that
        #: the check is about **which** door is used, and not about how
        #: well a one-passage corpus scores.
        settings.refuse_threshold = threshold
        return GroundedAssistant(_retriever(settings), _provider(), settings)

    def test_the_remembered_page_is_handed_to_the_model_as_external(self):
        from campus_pu.personal import PersonalContext

        note = web_memory.make(
            self.QUESTION,
            title="Scholarship notice",
            url="https://pu.edu.bd/scholarship",
            source="pu.edu.bd",
            snippet="Applications close on 30 November.",
        )
        context = PersonalContext()
        context.web_notes = [note]
        assistant = self._assistant()
        prepared = assistant._prepare(self.QUESTION, personal=context)
        external = [
            source
            for source in prepared.source_payloads
            if source.get("authority") == "external"
        ]
        self.assertEqual(len(external), 1)
        self.assertEqual(external[0]["url"], "https://pu.edu.bd/scholarship")
        self.assertTrue(prepared.web_remembered)

    def test_the_web_is_not_searched_when_the_page_is_remembered(self):
        from campus_pu.personal import PersonalContext

        calls: list[str] = []

        from campus_pu.integrations import websearch

        original = websearch.search

        def counted(query: str, **kwargs):
            calls.append(query)
            return original(query, **kwargs)

        websearch.search = counted
        try:
            note = web_memory.make(
                self.QUESTION,
                title="Scholarship notice",
                url="https://pu.edu.bd/scholarship",
                source="pu.edu.bd",
                snippet="Applications close on 30 November.",
            )
            context = PersonalContext()
            context.web_notes = [note]
            assistant = self._assistant()
            prepared = assistant._prepare(self.QUESTION, personal=context)
            self.assertEqual(calls, [])
            self.assertFalse(prepared.web_attempted)
        finally:
            websearch.search = original

    def test_a_question_the_corpus_answers_is_answered_from_the_corpus(self):
        """The corpus comes first, even when a page is remembered."""

        from campus_pu.personal import PersonalContext

        context = PersonalContext()
        context.web_notes = [
            web_memory.make(
                "what time does the library reading room open?",
                title="Library hours",
                url="https://pu.edu.bd/library",
                snippet="The library opens at 9 a.m.",
            )
        ]
        assistant = self._assistant()
        prepared = assistant._prepare(
            "what time does the library reading room open?", personal=context
        )
        external = [
            source
            for source in prepared.source_payloads
            if source.get("authority") == "external"
        ]
        self.assertEqual(external, [])
        self.assertFalse(prepared.web_remembered)


def _provider():
    """A provider that must not be called: the check is about the plumbing."""

    from campus_pu.llm.provider import LLMProvider

    class _Provider(LLMProvider):
        name = "fake"

        def __init__(self):
            super().__init__("fake-1")

        def generate(self, prompt, *, system="", temperature=0.1, max_tokens=900):
            raise AssertionError("the model must not be called for this check")

    return _Provider()


def _retriever(settings):
    """A retriever over a corpus that holds nothing about the question.

    The corpus is about the library and the question is about the
    scholarship, so the gate does not open and the web is the door that
    would be used.
    """

    from campus_pu.corpus.models import Chunk, Document
    from campus_pu.corpus.store import CorpusIndex
    from campus_pu.retrieval.hybrid import HybridRetriever
    from campus_pu.textproc import content_tokens

    body = "The library reading room opens at 10 a.m. and closes at 8 p.m."
    chunk = Chunk(
        chunk_id="doc-1#0000",
        doc_id="doc-1",
        title="Library hours",
        text=body,
        ordinal=0,
        page=1,
        section="Reading room",
        tokens=content_tokens(body),
    )
    document = Document(doc_id="doc-1", title="Library hours", path="x", page_count=1)
    index = CorpusIndex(documents=[document], chunks=[chunk], embeddings=None, manifest={})
    return HybridRetriever(index, settings)


class TestTheQuery(unittest.TestCase):
    """The query names the university, so the pages come back about it."""

    def test_a_question_about_this_university_carries_its_name(self):
        from campus_pu.integrations import websearch

        query = websearch.search_query_for(
            "what is the scholarship application deadline for the spring semester?"
        )
        self.assertIn("Presidency University", query)
        #: The student's own words are still in it.
        self.assertIn("scholarship application deadline", query)

    def test_a_question_that_already_names_it_is_left_alone(self):
        from campus_pu.integrations import websearch

        question = "what is the scholarship deadline at Presidency University?"
        self.assertEqual(websearch.search_query_for(question), question)

    def test_the_weather_is_not_given_a_university(self):
        from campus_pu.integrations import websearch

        question = "what is the weather in Dhaka today?"
        self.assertEqual(websearch.search_query_for(question), question)

    def test_a_question_about_the_world_is_not_given_a_university(self):
        from campus_pu.integrations import websearch

        question = "who won the last CSE programming contest?"
        self.assertEqual(websearch.search_query_for(question), question)


if __name__ == "__main__":
    unittest.main()
