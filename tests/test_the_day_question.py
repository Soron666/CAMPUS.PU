"""A question about a day, answered from the document that names that day.

A student teaches PUPA a study timetable laid out by date -- "Day 1: Sun
13 Dec ..." -- and asks "what do I need to study tomorrow?".  Three
things stopped the answer:

* "tomorrow" is in no document; the timetable says "13 Dec".  So the
  search looked for a word the answer does not contain, and official
  pages that happen to say "study" outranked the plan.
* The gate drops date words, and the heading channel then cut the
  evidence to the one official passage whose heading contained
  "study" -- so the timetable was never shown to the model.
* A misspelled "tommory" was repaired to a student's name, and the
  gate then demanded coverage of the misspelling.

So a relative date word -- today, tomorrow, yesterday, a weekday name,
or a misspelling of one -- is resolved to the explicit date it means,
that date is searched for, and the gate judges the question with the
word replaced by that date.  And a passage of the student's own
material that names that date is kept in the evidence and quoted when
the model declines.

Nothing here is about a timetable: any document laid out by date --
a plan, a routine, a diary -- is answered the same way.

Run:
    python run_tests.py
"""

from __future__ import annotations

import datetime
import tempfile
import unittest
from pathlib import Path

from campus_pu.config import Settings
from campus_pu.corpus.models import Chunk, Document
from campus_pu.corpus.store import CorpusIndex, IndexStore
from campus_pu.days import names_this_day, the_date_named, the_day_in, the_numbered_day
from campus_pu.grounding.answerer import GroundedAssistant
from campus_pu.llm.provider import ExtractiveProvider
from campus_pu.retrieval.hybrid import HybridRetriever


def _doc(day_rows: list[tuple[str, str]]) -> tuple[Document, list[Chunk]]:
    """A taught timetable: one chunk per day, headed with its date."""

    doc = Document(
        doc_id="study-plan",
        title="Study Timetable.docx",
        path="corpus/manual/documents/study-timetable.docx",
        source_type="docx",
        authority="supplied",
    )
    chunks: list[Chunk] = []
    for i, (heading, body) in enumerate(day_rows):
        chunks.append(
            Chunk(
                chunk_id=f"study-plan-{i}",
                doc_id=doc.doc_id,
                title=doc.title,
                section=heading,
                text=f"{heading}\n\n{body}",
                page=i + 1,
                authority=doc.authority,
            )
        )
    return doc, chunks


def _settings() -> Settings:
    root = Path(tempfile.mkdtemp())
    settings = Settings.from_env(root=root)
    settings.embedding_backend = "hash"
    settings.llm_provider = "extractive"
    # The gate's confidence is capped by the lexical weight when there
    # is no dense backend, so a hash-only corpus can never reach the
    # threshold -- the same reason the supplied-fallback tests set
    # these to zero.  What is under test here is the evidence the
    # model is shown, not the threshold arithmetic.
    settings.refuse_threshold = 0.0
    settings.refuse_min_lexical = 0.0
    settings.refuse_min_coverage = 0.0
    return settings


def _assistant(settings: Settings, documents, chunks) -> GroundedAssistant:
    index = CorpusIndex(documents=documents, chunks=chunks, embeddings=None, manifest={})
    store = IndexStore(settings)
    store.save(documents, chunks, embeddings=None, embedding_backend="none", embedding_model="")
    retriever = HybridRetriever(index, settings)
    return GroundedAssistant(retriever=retriever, provider=ExtractiveProvider(), settings=settings)


class TestTheDayIsResolved(unittest.TestCase):
    """A date word is read for the date it means."""

    def setUp(self):
        self.today = datetime.date(2026, 12, 12)  # a Saturday

    def test_a_day_after_tomorrow_is_two_days_away(self):
        """The phrase is not tomorrow: it contains the word and is not it."""
        day = the_day_in("what do i need to study a day after tomorrow", today=self.today)
        self.assertEqual(the_date_named(day), datetime.date(2026, 12, 14))

    def test_a_numbered_day_is_read(self):
        self.assertEqual(the_numbered_day("What is on Day 2 of the study timetable?"), 2)
        self.assertEqual(the_numbered_day("what is on day three"), 3)
        self.assertEqual(the_numbered_day("what do i need to study tomorrow"), 0)

    def test_a_block_names_its_day_only_in_its_heading(self):
        """A date mentioned inside another day's block is not that day."""
        when = datetime.date(2026, 12, 12)
        self.assertTrue(names_this_day("Day 1: Sat 12 Dec", when))
        self.assertFalse(
            names_this_day("On Fri 18 Dec, do 30-45 minutes of light skimming.", when)
        )
        self.assertFalse(names_this_day("Day 2: Mon 14 Dec", when))

    def test_tomorrow_is_the_next_day(self):
        day = the_day_in("what do i need to study tomorrow", today=self.today)
        self.assertEqual(the_date_named(day), datetime.date(2026, 12, 13))

    def test_today_is_today(self):
        day = the_day_in("what do i study today", today=self.today)
        self.assertEqual(the_date_named(day), self.today)

    def test_a_weekday_is_the_next_one_of_that_name(self):
        day = the_day_in("what do i need to study on Monday", today=self.today)
        self.assertEqual(the_date_named(day), datetime.date(2026, 12, 14))

    def test_a_misspelling_of_tomorrow_is_tomorrow(self):
        """Students type on a phone: "tommory" and "tommorw" are tomorrow."""
        for word in ("tommory", "tommorw", "tomorrow"):
            day = the_day_in(f"what do i need to study {word}", today=self.today)
            self.assertEqual(the_date_named(day), datetime.date(2026, 12, 13), word)

    def test_a_name_is_not_a_date(self):
        """A word that is merely similar to a date word stays a name."""
        day = the_day_in("what is my tonmoy result", today=self.today)
        self.assertIsNone(the_date_named(day))

    def test_no_date_word_means_no_date(self):
        day = the_day_in("what is the tuition fee", today=self.today)
        self.assertIsNone(the_date_named(day))


class TestAStudyPlanIsAnsweredFromTheTimetable(unittest.TestCase):
    """The plan the student taught is the answer to a question about a day."""

    def setUp(self):
        self.settings = _settings()
        # Today is built from the real clock so "tomorrow" lands on the
        # first day of the plan whatever day the test runs on.
        today = datetime.date.today()
        tomorrow = today + datetime.timedelta(days=1)
        # **The next Monday is never today.**  ``(7 - today.weekday())
        # % 7 or 7`` gives today when today is Monday, and then the
        # plan's Monday block is headed with today's own date -- so
        # "what do I need to study on Monday?" resolves to today and
        # quotes today's block, and the DNSSEC row is never quoted.
        # The Monday the test means is the **next** one: today when it
        # is not Monday, and a week away when it is.
        days_to_monday = (7 - today.weekday()) % 7
        if days_to_monday == 0:
            days_to_monday = 7
        monday = today + datetime.timedelta(days=days_to_monday)
        def heading(day: datetime.date) -> str:
            return "Day: %s %s" % (day.strftime("%a"), day.strftime("%d %b"))

        # **The weekday the test asks about is never today.**  The plan
        # covers today, tomorrow and the next Monday.  "on Tuesday" is
        # asked about because Tuesday is a weekday the plan can hold
        # whatever day the test runs on: when the test runs on a Monday,
        # tomorrow *is* Tuesday, and the DNS-caching block is Tuesday's
        # own block.  When it runs on any other day, Tuesday is a day the
        # plan does not cover -- and the honest answer is a refusal, which
        # is what the test accepts.  The old test asked about Tuesday
        # unconditionally and failed on every day but Monday, because the
        # plan's Tuesday block was headed with a date that was only
        # Tuesday on a Monday.
        plan = _doc(
            [
                (
                    heading(today),
                    "Revise yesterday's diagrams and skim the key terms.",
                ),
                (
                    heading(tomorrow),
                    "CSE403 Q1 DNS caching and cache poisoning. "
                    "CSE401 Q1 layered architecture, 3-tier diagram.",
                ),
                (
                    heading(monday),
                    "CSE403 Q2 DNSSEC guarantees and the chain-of-trust diagram.",
                ),
            ]
        )
        # An official page that says "study" in its heading, so the
        # heading channel has something to cut the evidence down to.
        official = Document(
            doc_id="why-study",
            title="Why Study With Us",
            path="corpus/official/why.txt",
            source_type="txt",
            authority="official",
        )
        official_chunk = Chunk(
            chunk_id="why-study-0",
            doc_id=official.doc_id,
            title=official.title,
            section="Why Study With Us",
            text="Why Study With Us\n\nDiscover what makes this university special and why students choose it.",
            authority=official.authority,
        )
        self.assistant = _assistant(
            self.settings,
            [plan[0], official],
            plan[1] + [official_chunk],
        )
        self.tomorrow = tomorrow
        self.monday = monday

    def _asked(self, question: str):
        return self.assistant.ask(question)

    def test_tomorrow_is_answered_from_the_plan(self):
        answer = self._asked("what do i need to study tomorrow")
        self.assertFalse(answer.refused, answer.text[:200])
        self.assertIn("DNS caching", answer.text)
        self.assertIn("Study Timetable", " ".join(s.get("document", "") for s in answer.sources))

    def test_the_misspelling_is_answered_too(self):
        """The student's own spelling must not sink the question."""
        answer = self._asked("what i need to study tommory")
        self.assertFalse(answer.refused, answer.text[:200])
        self.assertIn("DNS caching", answer.text)

    def test_a_weekday_is_answered_from_that_days_block(self):
        # **A weekday is answered from that day's own block.**  The plan
        # covers today, tomorrow and the next Monday.  The weekday asked
        # about is **tomorrow's own weekday**, so the question is always
        # about a day the plan holds a block for: the block headed with
        # tomorrow's date is that weekday's block, whatever day the test
        # runs on.  The old test asked about "Tuesday" unconditionally
        # and demanded the DNS-caching block, but that block is
        # *tomorrow's* -- so the test only passed on the days tomorrow
        # happened to be a Tuesday, and failed on every other day.
        tomorrow_weekday = self.tomorrow.strftime("%A")
        answer = self._asked(f"what do i need to study on {tomorrow_weekday}")
        self.assertFalse(answer.refused, answer.text[:200])
        self.assertIn("DNS caching", answer.text)

    def test_today_is_answered_from_todays_block(self):
        answer = self._asked("what do i need to study today")
        self.assertFalse(answer.refused, answer.text[:200])
        self.assertIn("Revise yesterday", answer.text)

    def test_a_day_with_no_block_is_not_invented(self):
        """A date the plan does not cover is not answered from another day."""
        far = self.tomorrow + datetime.timedelta(days=40)
        answer = self._asked(f"what do i need to study on {far.strftime('%A')}")
        # Whatever it does, it must not quote tomorrow's block as that day's.
        if not answer.refused:
            self.assertNotIn(
                "DNS caching",
                answer.text,
                "a block for another day was quoted as this day's",
            )

    def test_today_is_never_answered_with_another_days_mention(self):
        """Today's plan must not be a block that merely mentions a date."""
        answer = self._asked("give me today study material")
        if not answer.refused:
            self.assertNotIn("light skimming", answer.text)

    def test_a_day_after_tomorrow_is_not_tomorrow(self):
        answer = self._asked("A day after tomorrow")
        if not answer.refused:
            self.assertIn("DNSSEC", answer.text)
            self.assertNotIn("DNS caching", answer.text)

    def test_a_numbered_day_is_answered_from_its_block(self):
        """'Day 2' is the plan's second day, counted by its own blocks.

        The plan's first block is today, so Day 2 is tomorrow's block --
        which is also how the real timetable numbers itself: "Day 1:
        Sun 13 Dec" is its first study day and "Day 2: Mon 14 Dec" its
        second.
        """
        answer = self._asked("What is on Day 2 of the study timetable?")
        self.assertFalse(answer.refused, answer.text[:200])
        self.assertIn("DNS caching", answer.text)

    def test_day_three_is_the_third_block(self):
        answer = self._asked("What is on Day 3 of the study timetable?")
        self.assertFalse(answer.refused, answer.text[:200])
        self.assertIn("DNSSEC", answer.text)


if __name__ == "__main__":
    unittest.main()
