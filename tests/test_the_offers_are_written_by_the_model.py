"""The offers are written by the model, and the student's own words stay.

The tips beside the box and the recommendation under an answer used to
be matched by rules: the line was compared with the words of a command
and the closest one was offered.  Now the model writes them, from the
student's own record and the line they wrote.

Two things are tested here:

* the model writes, and what it writes is read;
* when the model cannot answer, the rules answer -- a suggestion is a
  nicety, and a nicety that fails must not take the answer with it.
"""

from __future__ import annotations

import unittest

from campus_pu import tailor


class _Model:
    """A model that answers with the text it was given."""

    def __init__(self, text: str = "", ok: bool = True) -> None:
        self.text = text
        self.ok = ok
        self.timeout = 120.0
        self.calls: list[dict] = []

    def generate(self, prompt: str, system: str = "", **kwargs):
        self.calls.append({"prompt": prompt, "system": system})
        from campus_pu.llm.provider import LLMResult

        return LLMResult(text=self.text, ok=self.ok, provider="fake")


ANSWER = """1. Still due in CSE437 | How much is due in 263 CSE437.19 Machine Learning? | three assignments are waiting
2. The makeup exam | What did the makeup assignment say? | it mentions an exam
"""


class TestTheOffers(unittest.TestCase):
    """What the model wrote is read."""

    def setUp(self):
        # The answers are held for a while, so that the same line typed
        # twice is not asked of the model twice.
        tailor.forget()

    def test_the_offers_are_read(self):
        model = _Model(ANSWER)
        found = tailor.offers(model, "how much is due", "Course: 263 CSE437.19")
        self.assertEqual(len(found), 2)
        self.assertEqual(
            found[0].question, "How much is due in 263 CSE437.19 Machine Learning?"
        )
        self.assertEqual(found[0].title, "Still due in CSE437")
        self.assertIn("three assignments", found[0].why)

    def test_the_student_s_own_words_are_in_the_prompt(self):
        model = _Model(ANSWER)
        tailor.offers(model, "how much is due", "Course: 263 CSE437.19")
        self.assertIn("how much is due", model.calls[0]["prompt"])

    def test_an_answer_that_cannot_be_read_is_no_answer(self):
        model = _Model("I am not sure what you mean.")
        self.assertEqual(tailor.offers(model, "how much is due", ""), [])

    def test_a_model_that_fails_is_no_answer(self):
        model = _Model(ANSWER, ok=False)
        self.assertEqual(tailor.offers(model, "how much is due", ""), [])

    def test_no_model_is_no_answer(self):
        self.assertEqual(tailor.offers(None, "how much is due", ""), [])

    def test_the_recommendation_says_the_line_back(self):
        found = tailor.offers(_Model(ANSWER), "how much is due", "")
        message = tailor.the_message("how much is due", found)
        self.assertIn("how much is due", message)
        self.assertIn("How much is due in 263 CSE437.19 Machine Learning?", message)

    def test_the_offer_carries_the_question_to_send(self):
        found = tailor.offers(_Model(ANSWER), "how much is due", "")
        sent = found[0].to_dict()
        self.assertEqual(sent["phrase"], found[0].question)
        self.assertEqual(sent["name"], "")


class TestTheChips(unittest.TestCase):
    """The chips under the box are written by the model."""

    def test_the_chips_are_read(self):
        chips = tailor.the_chips(_Model(ANSWER), "Course: 263 CSE437.19")
        self.assertEqual(len(chips), 2)
        self.assertEqual(chips[0]["title"], "Still due in CSE437")
        self.assertEqual(
            chips[0]["question"], "How much is due in 263 CSE437.19 Machine Learning?"
        )
        self.assertIn("three assignments", chips[0]["sub"])

    def test_no_model_is_no_chips(self):
        self.assertEqual(tailor.the_chips(None, "Course: 263 CSE437.19"), [])


class TestTheContext(unittest.TestCase):
    """The model is told what is true about this student."""

    class _Records:
        courses = [
            {
                "name": "263 CSE437.19 Machine Learning",
                "assignments": [
                    {
                        "title": "Mid Exam Makeup Assignment",
                        "due": "2026-12-12",
                        "submission_state": "not turned in",
                    }
                ],
            }
        ]
        groups = [{"name": "CSE437-19", "unread": 3}]
        important = [{"title": "Sheikh Hasanul Banna: it is about marks"}]

    def test_the_context_holds_the_waiting_work(self):
        context = tailor.the_context(self._Records())
        self.assertIn("263 CSE437.19 Machine Learning", context)
        self.assertIn("Mid Exam Makeup Assignment", context)
        self.assertIn("CSE437-19", context)
        self.assertIn("Sheikh Hasanul Banna", context)


if __name__ == "__main__":
    unittest.main()
