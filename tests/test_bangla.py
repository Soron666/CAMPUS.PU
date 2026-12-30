"""A Bangla question is a question asked in English.

Half the students who use CAMPUS.PU ask in Bangla.  The corpus is written in
English, so a Bangla question has to be read in two languages at once: the
student writes "পরীক্ষার ফি কত টাকা?" and the document that answers it says
"Exam Fee".

The tests here check the four properties that make that work:

1. **The glossary reads the question offline.**  No model call, no network, and
   the English it produces is the English the documents use.
2. **The gate judges the Bangla words, per word.**  A passage that says
   "exam" covers "পরীক্ষা"; it does not cover "ফি" unless it says fee.  A
   question the passage does not cover is still refused.
3. **The retrieval searches in English** while the answer is still about the
   Bangla question the student asked.
4. **The model is asked only when the glossary cannot read the question**,
   and its gloss is merged with the glossary's rather than replacing it.
"""

from __future__ import annotations

import unittest

from campus_pu import bilingual
from campus_pu.config import Settings
from campus_pu.corpus.models import Chunk, Document
from campus_pu.corpus.store import CorpusIndex
from campus_pu.grounding.answerer import GroundedAssistant
from campus_pu.llm.provider import LLMProvider, LLMResult
from campus_pu.personal import _is_personal, detect_topics
from campus_pu.retrieval.hybrid import HybridRetriever
from campus_pu.textproc import content_tokens, stem


class RecordingProvider(LLMProvider):
    """A provider that records every prompt it is given."""

    name = "recording"

    def __init__(self, text: str = "The exam fee is 1,200 BDT [S1].") -> None:
        super().__init__("recording-1")
        self.prompts: list[str] = []
        self.systems: list[str] = []
        self.text = text

    def generate(self, prompt, *, system="", temperature=0.1, max_tokens=900):
        self.prompts.append(prompt)
        self.systems.append(system)
        return LLMResult(
            text=self.text, ok=True, provider=self.name, model=self.model
        )


def make_index() -> CorpusIndex:
    """A corpus with one English passage about the exam fee."""

    body = (
        "The exam fee for each course is 1,200 BDT. The fee is payable at "
        "the Controller's Office during registration."
    )
    chunk = Chunk(
        chunk_id="doc-1#0000",
        doc_id="doc-1",
        title="Fees",
        text=body,
        ordinal=0,
        page=1,
        section="Examination fee",
        tokens=content_tokens(body),
    )
    document = Document(doc_id="doc-1", title="Fees", path="x", page_count=1)
    return CorpusIndex(
        documents=[document], chunks=[chunk], embeddings=None, manifest={}
    )


def make_settings() -> Settings:
    """Settings for a corpus with no dense vectors.

    The grounding threshold is lowered because the confidence is a blend
    of the two channels, and a one-passage corpus has no dense half:
    the blend can never reach the shipped threshold.  The tests here are
    about which words the gate demands, not about the number.
    """

    settings = Settings()
    settings.refuse_threshold = 0.4
    return settings


def make_assistant(provider: LLMProvider | None = None):
    settings = make_settings()
    retriever = HybridRetriever(make_index(), settings)
    return GroundedAssistant(
        retriever, provider or RecordingProvider(), settings
    )


class TestGlossary(unittest.TestCase):
    """The curated list of the words a university student asks about."""

    def test_a_bangla_question_is_recognised(self):
        self.assertTrue(bilingual.is_bangla_question("পরীক্ষার ফি কত টাকা?"))
        self.assertTrue(bilingual.is_bangla_question("আমার ফলাফল কত?"))
        self.assertFalse(bilingual.is_bangla_question("What is the exam fee?"))
        self.assertFalse(bilingual.is_bangla_question(""))

    def test_the_glossary_reads_the_terms_of_a_university(self):
        terms = bilingual.glossary_terms("পরীক্ষার ফি কত টাকা?")
        self.assertIn("exam", terms)
        self.assertIn("fee", terms)
        self.assertIn("money", terms)

    def test_the_glossary_reads_a_word_and_its_case_forms(self):
        # "ভর্তির" and "ভর্তি" are the same word to the stemmer, and
        # both have to be read.
        for text in ("ভর্তির ফি কত?", "ভর্তি কিভাবে?"):
            self.assertIn("admission", bilingual.glossary_terms(text), text)

    def test_a_word_the_glossary_does_not_hold_contributes_nothing(self):
        self.assertEqual(bilingual.glossary_terms("ঝড়ঝাঁট"), [])

    def test_coverage_is_the_share_of_the_question_it_can_read(self):
        self.assertEqual(bilingual.glossary_coverage("পরীক্ষার ফি কত টাকা?"), 1.0)
        # A word it cannot read brings the coverage down.
        self.assertLess(bilingual.glossary_coverage("পরীক্ষার ফি ঝড়ঝাঁট"), 1.0)

    def test_the_reading_keeps_the_bangla_and_adds_the_english(self):
        reading = bilingual.english_reading("পরীক্ষার ফি কত টাকা?")
        self.assertIn("পরীক্ষার", reading)
        self.assertIn("exam", reading)


class TestBanglaGroups(unittest.TestCase):
    """The gate's half of the translation."""

    def test_a_group_is_keyed_on_the_stem_the_gate_sees(self):
        groups = bilingual.bangla_groups("পরীক্ষার ফি কত টাকা?")
        for token in content_tokens("পরীক্ষার ফি কত টাকা?"):
            self.assertIn(token, groups, token)

    def test_the_group_says_which_english_words_stand_for_the_bangla_one(self):
        groups = bilingual.bangla_groups("পরীক্ষার ফি কত টাকা?")
        # The key is the stem, because that is the form the gate's
        # content words take.
        self.assertIn("exam", groups[stem("পরীক্ষার")])
        self.assertIn("fee", groups[stem("ফি")])

    def test_a_word_the_glossary_cannot_read_has_no_group(self):
        groups = bilingual.bangla_groups("পরীক্ষার ঝড়ঝাঁট কত?")
        self.assertNotIn(stem("ঝড়ঝাঁট"), groups)


class TestTheGateOnBangla(unittest.TestCase):
    """The passage has to hold the answer, in either language."""

    def _search(self, question: str):
        settings = make_settings()
        retriever = HybridRetriever(make_index(), settings)
        groups = bilingual.bangla_groups(question)
        reading = bilingual.reading_from_groups(question, groups)
        return retriever.search(
            reading, gate_query=question, gate_groups=groups or None
        )

    def test_an_english_passage_answers_the_bangla_question(self):
        result = self._search("পরীক্ষার ফি কত টাকা?")
        self.assertTrue(result.sufficient, result.reason)

    def test_the_english_question_asks_the_same_thing(self):
        result = self._search("What is the exam fee?")
        self.assertTrue(result.sufficient, result.reason)

    def test_a_word_the_passage_does_not_hold_still_refuses(self):
        # The passage says nothing about a hostel, so the hostel half of
        # the question is not answered by it.
        result = self._search("হোস্টেলের ফি কত?")
        self.assertFalse(result.sufficient, result.reason)

    def test_an_english_question_is_not_made_easier_by_the_groups(self):
        """The groups are only for the Bangla words.

        Without them an English question is judged on its own words, and
        it must still be refused when the passage does not cover them.
        """

        settings = make_settings()
        retriever = HybridRetriever(make_index(), settings)
        result = retriever.search("What is the hostel fee?", gate_query=None)
        self.assertFalse(result.sufficient, result.reason)


class TestQuestionWords(unittest.TestCase):
    """A question word says how the question is put, not what it is about.

    "কত" means "how much", and no document answers "how much".  The
    English side gets this from the stopword list -- "what" and "how"
    never reach the content -- and the Bangla side has to be told the
    same rule, or a question that asks "how much" is refused by a
    passage that never says "how much".  That refusal has nothing to do
    with whether the corpus holds the answer.
    """

    def test_a_bangla_question_word_is_recognised(self):
        self.assertTrue(bilingual.is_question_word("কত"))
        self.assertTrue(bilingual.is_question_word("কোন"))
        self.assertTrue(bilingual.is_question_word("কবে"))

    def test_a_bangla_subject_word_is_not_a_question_word(self):
        for word in ("ফি", "পরীক্ষা", "ভর্তি", "ক্লাস"):
            self.assertFalse(bilingual.is_question_word(word), word)

    def test_a_question_word_is_not_counted_towards_the_coverage(self):
        """The English and the Bangla question are held to the same bar."""

        settings = make_settings()
        retriever = HybridRetriever(make_index(), settings)
        # The passage holds "exam fee".  The Bangla question asks for the
        # exam fee "how much" -- and no passage says "how much".
        groups = bilingual.bangla_groups("পরীক্ষার ফি কত?")
        reading = bilingual.reading_from_groups("পরীক্ষার ফি কত?", groups)
        result = retriever.search(
            reading, gate_query="পরীক্ষার ফি কত?", gate_groups=groups or None
        )
        self.assertTrue(result.sufficient, result.reason)


class TestTheBanglaRefusal(unittest.TestCase):
    """A refusal in Bangla is a refusal; in English it is a shrug.

    A student who asked in Bangla is answered in Bangla, and that
    includes the refusal -- the refusal is the answer they get when the
    corpus is silent, so it has to be an answer in their language too.
    """

    def test_a_refused_bangla_question_is_refused_in_bangla(self):
        assistant = make_assistant()
        answer = assistant.ask("ঝড়ঝাঁট সম্পর্কে কি কিছু জানা যায়?")
        if not answer.refused:
            self.skipTest("the corpus answered the question")
        self.assertTrue(
            any("\u0980" <= ch <= "\u09ff" for ch in answer.text),
            "the refusal has to be in Bangla: " + answer.text[:120],
        )

    def test_an_english_question_is_still_refused_in_english(self):
        assistant = make_assistant()
        answer = assistant.ask("What do you know about the weather forecast?")
        if not answer.refused:
            self.skipTest("the corpus answered the question")
        self.assertFalse(
            any("\u0980" <= ch <= "\u09ff" for ch in answer.text),
            "the English refusal must stay in English",
        )


class TestTheCommonWords(unittest.TestCase):
    """The words a student reaches for when something has happened.

    They were missing from the glossary, and a word the glossary does
    not know is a word the model has to be asked about -- which is a
    question whose answer changes from one call to the next, and a
    question that cannot be asked at all when there is no model.  The
    glossary is the reliable layer, so the common words belong there.
    """

    QUESTION = "মেডিকেল সেন্টারের জরুরি নম্বর কত?"

    def test_the_glossary_reads_the_question_without_the_model(self):
        self.assertEqual(bilingual.glossary_coverage(self.QUESTION), 1.0)

    def test_the_words_are_the_ones_the_corpus_uses(self):
        terms = bilingual.glossary_terms(self.QUESTION)
        self.assertIn("medical", terms)
        self.assertIn("emergency", terms)
        # The corpus writes "Medical Center"; a student may write
        # "centre".  Both have to reach it.
        self.assertTrue({"centre", "center"} & set(terms))

    def test_the_gate_gets_a_group_for_every_word_of_the_question(self):
        groups = bilingual.bangla_groups(self.QUESTION)
        for token in content_tokens(self.QUESTION):
            self.assertIn(token, groups, token)


class TestTheBanglaAnswer(unittest.TestCase):
    """The answer is about the question the student asked."""

    def test_the_model_is_given_the_bangla_question(self):
        provider = RecordingProvider()
        assistant = make_assistant(provider)
        assistant.ask("পরীক্ষার ফি কত টাকা?")
        self.assertTrue(provider.prompts)
        self.assertIn("পরীক্ষার ফি কত টাকা?", provider.prompts[0])

    def test_a_bangla_question_is_answered_not_refused(self):
        assistant = make_assistant()
        answer = assistant.ask("পরীক্ষার ফি কত টাকা?")
        self.assertFalse(answer.refused, answer.refusal_reason)

    def test_the_glossary_is_tried_before_the_model_is_asked(self):
        """A question the glossary can read costs no model call.

        The model is only asked for the words the glossary does not have,
        so a question it can read is answered without the extra round
        trip.
        """

        class NoCallProvider(RecordingProvider):
            def generate(self, prompt, *, system="", temperature=0.1, max_tokens=900):
                raise AssertionError("the model must not be asked")

        assistant = make_assistant(NoCallProvider())
        prepared = assistant._prepare("পরীক্ষার ফি কত টাকা?")
        self.assertTrue(prepared.search.sufficient, prepared.search.reason)
        self.assertTrue(prepared.groups)

    def test_the_model_is_asked_when_the_glossary_cannot_read_the_question(self):
        class GlossProvider(RecordingProvider):
            def generate(self, prompt, *, system="", temperature=0.1, max_tokens=900):
                self.prompts.append(prompt)
                self.systems.append(system)
                if "one word per line" in system:
                    return LLMResult(
                        text="ঝড়ঝাঁট = storm\n",
                        ok=True,
                        provider=self.name,
                        model=self.model,
                    )
                return LLMResult(
                    text="The answer [S1].", ok=True, provider=self.name, model=self.model
                )

        provider = GlossProvider()
        assistant = make_assistant(provider)
        prepared = assistant._prepare("পরীক্ষার ঝড়ঝাঁট কত?")
        self.assertTrue(
            any("one word per line" in system for system in provider.systems),
            provider.systems,
        )
        self.assertIn(stem("ঝড়ঝাঁট"), prepared.groups)


class TestTheModelGloss(unittest.TestCase):
    """Reading the model's gloss."""

    def test_a_gloss_is_read_word_by_word(self):
        groups = bilingual.parse_gloss(
            "পরীক্ষা = exam, examination\nফি = fee\n"
        )
        self.assertEqual(groups[stem("পরীক্ষা")], ["exam", "examination"])
        self.assertEqual(groups[stem("ফি")], ["fee"])

    def test_the_numbering_a_model_adds_is_stripped(self):
        groups = bilingual.parse_gloss("1. পরীক্ষা = exam\n")
        self.assertIn(stem("পরীক্ষা"), groups)

    def test_a_line_that_cannot_be_read_is_dropped(self):
        groups = bilingual.parse_gloss(
            "Here is the list:\nপরীক্ষা = exam\nnonsense\n= exam\n"
        )
        self.assertEqual(list(groups), [stem("পরীক্ষা")])

    def test_an_english_line_is_not_a_bangla_word(self):
        groups = bilingual.parse_gloss("Bangla = English\nপরীক্ষা = exam\n")
        self.assertEqual(list(groups), [stem("পরীক্ষা")])

    def test_the_groups_are_merged_and_the_glossary_keeps_its_word(self):
        merged = bilingual.merge_groups(
            {stem("ফি"): ["fee"]},
            {stem("ফি"): ["fee", "tuition"], stem("ঝড়ঝাঁট"): ["storm"]},
        )
        self.assertEqual(merged[stem("ফি")], ["fee", "tuition"])
        self.assertEqual(merged[stem("ঝড়ঝাঁট")], ["storm"])


class TestBanglaTopics(unittest.TestCase):
    """A Bangla question is a question about the right subject."""

    def test_the_bangla_word_for_attendance_is_the_attendance_topic(self):
        self.assertIn("attendance", detect_topics("আমার উপস্থিতি কত?"))

    def test_the_bangla_words_for_money_are_the_fees_topic(self):
        self.assertIn("fees", detect_topics("আমার পরীক্ষার ফি কত?"))

    def test_the_bangla_word_for_a_result_is_the_results_topic(self):
        self.assertIn("results", detect_topics("আমার ফলাফল কত?"))

    def test_the_bangla_word_for_a_schedule_is_the_schedule_topic(self):
        self.assertIn("schedule", detect_topics("আমার ক্লাস সময়সূচি"))

    def test_a_word_that_merely_contains_another_is_not_a_trigger(self):
        """"কত" means "how many", and it is not about attendance.

        The phrase trigger "how many classes" is one trigger: letting its
        word "many" match on its own made every Bangla question that
        asked "how much" a question about attendance.
        """

        self.assertNotIn("attendance", detect_topics("পরীক্ষার ফি কত?"))

    def test_the_english_topics_are_untouched(self):
        self.assertIn("attendance", detect_topics("what is my attendance"))
        self.assertIn("fees", detect_topics("how much is the tuition fee"))
        self.assertNotIn("attendance", detect_topics("how many credits"))


class TestBanglaPersonalQuestions(unittest.TestCase):
    """A question about the university is not a question about the student.

    In English the two are told apart by the pronoun and by the length
    of the question.  In Bangla the length does not work -- a whole
    sentence can be four words long -- so the rule is the subject: a
    subject that exists only for one student is the student's, and a
    subject the university publishes is the university's.
    """

    def test_a_public_bangla_question_is_not_a_personal_one(self):
        self.assertFalse(_is_personal("পরীক্ষার ফি কত টাকা?"))
        self.assertFalse(_is_personal("হোস্টেলের ফি কত?"))
        self.assertFalse(_is_personal("পরীক্ষা কবে?"))
        self.assertFalse(_is_personal("ক্লাস সময়সূচি কোনটা?"))

    def test_a_subject_that_exists_only_for_one_student_is_personal(self):
        self.assertTrue(_is_personal("ফলাফল কত?"))
        self.assertTrue(_is_personal("উপস্থিতি?"))

    def test_saying_my_makes_it_personal(self):
        self.assertTrue(_is_personal("আমার ফলাফল কত?"))
        self.assertTrue(_is_personal("আমার পরীক্ষার ফি কত?"))
        self.assertTrue(_is_personal("আমার উপস্থিতি কত?"))

    def test_the_english_rule_is_untouched(self):
        self.assertFalse(_is_personal("What is the exam fee?"))
        self.assertTrue(_is_personal("attendance?"))
        self.assertTrue(_is_personal("my dues"))


class TestBoundedBanglish(unittest.TestCase):
    """Common romanised terms widen retrieval without widening evidence."""

    def test_known_terms_are_mapped_and_unknown_words_are_left_alone(self):
        question = "porikkhar fee koto?"
        groups = bilingual.banglish_groups(question)
        self.assertTrue(bilingual.is_banglish_question(question))
        self.assertIn("exam", groups[stem("porikkhar")])
        self.assertTrue(bilingual.is_question_word("koto"))
        self.assertFalse(bilingual.banglish_groups("my qxyz fee"))

    def test_public_banglish_question_is_not_misrouted_to_the_record(self):
        self.assertFalse(_is_personal("porikkhar fee koto?"))
        self.assertTrue(_is_personal("amar result koto?"))

    def test_the_answerer_carries_banglish_groups_into_retrieval(self):
        assistant = make_assistant(RecordingProvider())
        prepared = assistant._prepare("porikkhar fee koto?")
        self.assertIn(stem("porikkhar"), prepared.groups)
        self.assertIn("exam", prepared.groups[stem("porikkhar")])
        self.assertIn("exam", prepared.search.query.lower())


if __name__ == "__main__":
    unittest.main()
