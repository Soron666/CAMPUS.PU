"""A question that points at the answer before it is written out in full.

The student asked "when is next semester starting", was told "Spring
2027", and then asked "when?" -- and was answered with the refusal that
says the question is outside what PUPA is here for.

These are the rules that stop that from happening: the follow-up is
recognised, the model writes the full question, and the question before
it is asked again when there is no model.
"""

from __future__ import annotations

import unittest

from campus_pu import scope, tailor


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


class TestAFollowUp(unittest.TestCase):
    """The questions that point at the answer before them."""

    def test_a_bare_when_is_a_follow_up(self):
        self.assertTrue(scope.is_a_follow_up("when?"))
        self.assertTrue(scope.is_a_follow_up("why?"))
        self.assertTrue(scope.is_a_follow_up("how much?"))

    def test_a_question_that_names_its_subject_is_not_a_follow_up(self):
        self.assertFalse(scope.is_a_follow_up("what about CSE403?"))
        self.assertFalse(scope.is_a_follow_up("my cgpa"))
        self.assertFalse(scope.is_a_follow_up("when is the semester registration"))

    def test_a_long_question_is_not_a_follow_up(self):
        self.assertFalse(
            scope.is_a_follow_up("when does the next semester registration open")
        )


class TestTheFullQuestion(unittest.TestCase):
    """The model writes the question the student meant."""

    def test_the_question_is_written_out(self):
        model = _Model("When does the next semester start?")
        asked = tailor.the_full_question(
            model, "when?", "when is next semester starting", "Spring 2027"
        )
        self.assertEqual(asked, "When does the next semester start?")

    def test_the_question_before_is_in_the_prompt(self):
        model = _Model("When does the next semester start?")
        tailor.the_full_question(
            model, "when?", "when is next semester starting", "Spring 2027"
        )
        self.assertIn("when is next semester starting", model.calls[0]["prompt"])
        self.assertIn("when?", model.calls[0]["prompt"])

    def test_no_model_is_no_question(self):
        self.assertEqual(
            tailor.the_full_question(
                None, "when?", "when is next semester starting", "Spring 2027"
            ),
            "",
        )

    def test_an_answer_that_is_not_a_question_is_no_question(self):
        model = _Model("Spring 2027")
        self.assertEqual(
            tailor.the_full_question(
                model, "when?", "when is next semester starting", "Spring 2027"
            ),
            "",
        )


if __name__ == "__main__":
    unittest.main()
