"""The surprise."""

from __future__ import annotations

import unittest

from campus_pu.surprise import Surprise, choose


class TestChoose(unittest.TestCase):
    """The surprise may not be wrong, and it is not the same one twice."""

    def test_a_true_thing_is_preferred(self):
        found = choose(
            {
                "courses": [
                    {
                        "name": "ENG 105",
                        "assignments": [
                            {"title": "Essay", "due": "2026-12-20", "submission_state": "not turned in"}
                        ],
                    }
                ]
            }
        )
        self.assertEqual(found.kind, "plan")
        self.assertIn("ENG 105", found.text)

    def test_the_drawing_is_always_there(self):
        found = choose({})
        self.assertTrue(found.art)
        self.assertTrue(found.art_kind)

    def test_the_surprise_never_makes_up_a_fact(self):
        # With nothing known about the student, the surprise can only be
        # the warm nothing: it must not claim to have read anything.
        found = choose({})
        self.assertIn(found.kind, ("chat",))

    def test_the_same_surprise_is_not_twice_in_a_row(self):
        state = {"questions": 20}
        first = choose(state)
        second = choose(state, avoid=first.kind)
        self.assertNotEqual(first.kind, second.kind)

    def test_it_says_where_the_truth_came_from(self):
        found = choose({"facts": [{"key": "name", "value": "Rasel"}]})
        self.assertTrue(found.why)

    def test_the_taught_word_is_remembered_out_loud(self):
        found = choose({"phrases": [{"phrase": "hw", "expansion": "homework", "count": 3}]})
        self.assertEqual(found.kind, "memory")
        self.assertIn("homework", found.text)

    def test_the_questions_are_counted(self):
        found = choose({"questions": 12})
        self.assertEqual(found.kind, "streak")
        self.assertIn("12", found.text)

    def test_it_carries_its_own_dict(self):
        found = choose({})
        data = found.to_dict()
        self.assertEqual(data["kind"], found.kind)
        self.assertIn("art", data)


if __name__ == "__main__":
    unittest.main()
