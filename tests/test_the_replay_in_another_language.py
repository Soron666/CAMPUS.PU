"""Say it again in the other language.

"Give reply in English" was answered with *"I could not find that in the
Presidency University documents I have"* -- the one answer that helps
nobody.  It was not a question about the university or about the
student: it was a request for the **last** answer, in the other
language.

So it is now what it is -- and the tests here hold it to that:

* the request is recognised, in English and in Bangla;
* a question that merely **mentions** a language is not a replay
  ("what does the syllabus say in English?" is a question);
* the previous question is asked again, with the answer in the language
  that was asked for;
* rule 6 of the system prompt is **replaced**, not obeyed -- and the
  ordinary prompt is not touched;
* the refusal follows the language as well.
"""

from __future__ import annotations

import unittest

from campus_pu.bilingual import replay_language
from campus_pu.conversation import Conversation
from campus_pu.grounding.answerer import GroundedAssistant, PreparedAnswer
from campus_pu.llm.prompts import SYSTEM_PROMPT, system_prompt_in
from campus_pu.retrieval.hybrid import SearchResult


class TestTheRequestIsRecognised(unittest.TestCase):
    """"Give reply in English" is a request, not a question."""

    def test_it_is_recognised_in_english(self):
        for phrase in (
            "Give reply in English",
            "give the reply in english",
            "answer in english",
            "reply in english please",
            "say it in english",
            "repeat in english",
            "same answer in english",
        ):
            self.assertEqual(replay_language(phrase), "english", phrase)

    def test_it_is_recognised_in_bangla(self):
        self.assertEqual(replay_language("ইংরেজিতে উত্তর দিন"), "english")
        self.assertEqual(replay_language("ইংরেজিতে আগের উত্তর দিন"), "english")
        self.assertEqual(replay_language("বাংলায় উত্তর দিন"), "bangla")
        self.assertEqual(replay_language("answer in bangla"), "bangla")

    def test_a_question_that_mentions_a_language_is_not_a_replay(self):
        """It says something else, so it is a question about that."""

        for phrase in (
            "what does the syllabus say in english",
            "tell me the fee in english",
            "what is the exam schedule in bangla",
            "my exam syllabus",
            "csc final exam syllabus",
            "when is my next exam",
        ):
            self.assertEqual(replay_language(phrase), "", phrase)

    def test_a_question_mark_means_it_is_a_question(self):
        self.assertEqual(replay_language("give the reply in english?"), "")

    def test_nothing_at_all_is_not_a_replay(self):
        self.assertEqual(replay_language(""), "")
        self.assertEqual(replay_language("give reply"), "")


class TestTheAnswerComesInTheLanguageAskedFor(unittest.TestCase):
    """Rule 6 is replaced, and only for the replay."""

    def test_the_ordinary_prompt_is_not_touched(self):
        self.assertEqual(system_prompt_in(""), SYSTEM_PROMPT)
        self.assertEqual(system_prompt_in("klingon"), SYSTEM_PROMPT)

    def test_the_english_prompt_says_english(self):
        prompt = system_prompt_in("english")
        self.assertIn("Answer in English", prompt)
        self.assertNotIn("Answer in the same language as the question", prompt)

    def test_the_bangla_prompt_says_bangla(self):
        prompt = system_prompt_in("bangla")
        self.assertIn("Answer in Bangla", prompt)
        self.assertNotIn("Answer in the same language as the question", prompt)

    def test_the_refusal_language_follows_the_request(self):
        assistant = object.__new__(GroundedAssistant)

        english = PreparedAnswer(
            question="আমার ফাইনাল পরীক্ষার তারিখ কবে?",
            search=SearchResult(query="x"),
            language="english",
        )
        bangla = PreparedAnswer(
            question="when is my final exam",
            search=SearchResult(query="x"),
            language="bangla",
        )
        ordinary = PreparedAnswer(
            question="আমার ফাইনাল পরীক্ষার তারিখ কবে?",
            search=SearchResult(query="x"),
        )
        self.assertFalse(assistant._answer_in_bangla(english))
        self.assertTrue(assistant._answer_in_bangla(bangla))
        self.assertTrue(assistant._answer_in_bangla(ordinary))


class TestThePreviousQuestionIsAskedAgain(unittest.TestCase):
    """The thread holds the question that was asked again."""

    def test_the_thread_keeps_the_previous_question(self):
        conversation = Conversation()
        conversation.add("আমার ফাইনাল পরীক্ষার তারিখ কবে?", "৪ ডিসেম্বর")
        self.assertEqual(conversation.turns[-1].question, "আমার ফাইনাল পরীক্ষার তারিখ কবে?")
        self.assertEqual(conversation.turns[-1].answer, "৪ ডিসেম্বর")


if __name__ == "__main__":
    unittest.main()
