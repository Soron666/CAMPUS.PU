"""PUPA's new life: the moods, the clothes, and the carrying.

What is checked here, and each of it would fail without the change it
belongs to:

1. **She has more than one face.**  Curious, sleepy, proud, surprised
   and playful are states she can be in, and each one moves the eyes,
   the ears or the head -- a mood that does not move anything is a
   name and not a mood.

2. **She wears what the day is.**  A knitted sweater for the cold, a
   raincoat for the monsoon, a nightcap for the small hours.

3. **The bubble is a bubble and not a white block.**  It was taken
   away because it was white; it is back because it is the colour of
   the page with the accent mixed into it.

4. **She behaves like a cat when she is picked up.**  She hangs from
   the hand, the legs let go of the floor, the tail hangs and flicks,
   the ears go back, she wriggles, she leans with the hand -- and she
   shakes herself off when she is put down.
"""

from __future__ import annotations

import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "campus_pu" / "api" / "web"


def _read(name: str) -> str:
    return (WEB / name).read_bytes().decode("utf-8")


class TestHerLook(unittest.TestCase):
    """She looks like the picture the student sent.

    A white, fat cat, and the t-shirt says PUPA.  The look is a skin
    over the same cat: the states, the costumes and the animations
    are the ones the other tests check, and this class only pins the
    look itself.
    """

    def setUp(self):
        self.css = _read("styles.css")
        self.html = _read("index.html")

    def test_she_is_a_white_cat(self):
        self.assertIn("--cat-fur: #ffffff;", self.css)
        self.assertIn("--cat-belly: #f4f4f8;", self.css)

    def test_the_tee_is_drawn_and_says_pupa(self):
        self.assertIn("cat-tee", self.html)
        self.assertIn("PUPA", self.html)
        # The lettering is on the shirt, not a separate badge.
        self.assertIn("cat-tee-letter", self.css)

    def test_the_shirt_has_a_colour_for_every_costume(self):
        for costume in (
            "everyday", "teacher", "engineer", "accountant", "librarian",
            "reader", "welcome", "sweater", "raincoat", "nightcap",
        ):
            self.assertIn(
                f".pupa.is-{costume} .cat-tee", self.css,
                f"{costume} has no shirt colour",
            )


class TestHerMoods(unittest.TestCase):
    """A mood that moves nothing is a name and not a mood."""

    def setUp(self):
        self.css = _read("styles.css")
        self.app = _read("app.js")

    def test_the_moods_are_states_she_can_be_in(self):
        for state in ("curious", "sleepy", "proud", "surprised", "playful"):
            self.assertIn(f'"{state}"', self.app, f"{state} is not a state")

    def test_each_mood_moves_something(self):
        for state in ("curious", "sleepy", "proud", "surprised", "playful"):
            block = self.css.split(f".pupa.is-{state} ")[1].split("}")[0]
            self.assertTrue(
                block.strip(),
                f"the {state} mood moves nothing at all",
            )

    def test_the_moods_are_in_the_stylesheet(self):
        for state in ("curious", "sleepy", "proud", "surprised", "playful"):
            self.assertIn(f".pupa.is-{state}", self.css)


class TestHerClothes(unittest.TestCase):
    """She wears what the day is."""

    def setUp(self):
        self.css = _read("styles.css")
        self.app = _read("app.js")
        self.html = _read("index.html")

    def test_the_new_outfits_are_costumes_she_wears(self):
        for costume in ("sweater", "raincoat", "nightcap"):
            self.assertIn(f'"{costume}"', self.app, f"{costume} is not a costume")

    def test_the_new_outfits_are_drawn(self):
        self.assertIn("pupa-cloth-sweater", self.html)
        self.assertIn("pupa-cloth-raincoat", self.html)
        self.assertIn("pupa-cloth-scarf", self.html)
        self.assertIn("pupa-hat-nightcap", self.html)

    def test_the_outfits_are_shown_when_they_are_worn(self):
        self.assertIn(".pupa.is-sweater .pupa-cloth-sweater", self.css)
        self.assertIn(".pupa.is-raincoat .pupa-cloth-raincoat", self.css)
        self.assertIn(".pupa.is-nightcap .pupa-hat-nightcap", self.css)

    def test_the_outfit_follows_the_day(self):
        self.assertIn("outfitForTheDay", self.app)
        self.assertIn("month >= 6 && month <= 9", self.app)
        self.assertIn("month === 12 || month <= 2", self.app)
        self.assertIn("hour >= 22 || hour < 5", self.app)


class TestTheBubble(unittest.TestCase):
    """A bubble, and not the one white thing on the page."""

    def setUp(self):
        self.css = _read("styles.css")

    def test_the_bubble_is_not_transparent_anymore(self):
        block = self.css.split(".pupa-bubble {")[1].split("}")[0]
        self.assertNotIn("background: transparent", block)
        self.assertIn("background: color-mix", block)

    def test_the_bubble_has_a_tail_again(self):
        self.assertIn(".pupa-bubble::after", self.css)
        self.assertNotIn(".pupa-bubble::after { content: none; }", self.css)

    def test_the_tail_points_at_her_which_way_it_is(self):
        self.assertIn(".pupa-bubble.below::after", self.css)

    def test_the_script_tells_the_bubble_which_side_it_is_on(self):
        self.assertIn('bubble.classList.toggle("below"', _read("app.js"))


class TestTheCarrying(unittest.TestCase):
    """A cat that is picked up hangs, wriggles, and shakes herself off."""

    def setUp(self):
        self.css = _read("styles.css")
        self.app = _read("app.js")

    def test_picking_her_up_is_a_state(self):
        self.assertIn('"held"', self.app)
        self.assertIn(".pupa.is-held", self.css)

    def test_she_hangs_and_the_legs_let_go_of_the_floor(self):
        self.assertIn(".pupa.is-held .pupa-leg-front", self.css)
        self.assertIn(".pupa.is-held .pupa-arm-front", self.css)

    def test_the_tail_hangs_and_flicks(self):
        self.assertIn(".pupa.is-held .pupa-tail", self.css)
        self.assertIn("pupa-tail-hang", self.css)

    def test_the_ears_go_back(self):
        self.assertIn(".pupa.is-held .pupa-ears", self.css)
        self.assertIn("pupa-ear-back", self.css)

    def test_she_wriggles(self):
        self.assertIn("pupa-writhe", self.css)

    def test_she_leans_with_the_hand_that_is_carrying_her(self):
        self.assertIn("--held-tilt", self.css)
        self.assertIn("--held-tilt", self.app)

    def test_she_shakes_herself_off_when_she_is_put_down(self):
        self.assertIn('"shake"', self.app)
        self.assertIn(".pupa.is-shake", self.css)
        self.assertIn("pupa-shake-off", self.css)

    def test_she_says_something_about_it(self):
        self.assertIn("I am being carried", self.app)


if __name__ == "__main__":
    unittest.main()
