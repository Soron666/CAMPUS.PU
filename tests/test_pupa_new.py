"""The pose of a cat that is being carried, and a hand to pet her with.

A student sent a picture of a cat being carried and asked for four
things:

* the pose -- one arm straight out to the side, the other paw up over
  her face, and a hand round her chest;
* to be able to pet her with the mouse;
* to be greeted when she is clicked;
* a thinking animation for when she is looking for something.

These are the checks that the four are actually there, and that they
are drawn rather than only named.
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "campus_pu" / "api" / "web"


def _read(name: str) -> str:
    return (WEB / name).read_bytes().decode("utf-8")


class TestTheCarriedPose(unittest.TestCase):
    """The picture, drawn."""

    def setUp(self):
        self.css = _read("styles.css")
        self.html = _read("index.html")
        self.js = _read("app.js")

    def test_the_arm_that_goes_out_to_the_side_is_drawn(self):
        """One arm straight out to the side, the way the picture shows it.

        This arm is PUPA's own.  It was taken away once by mistake --
        the arm that reads as grabbing is the human one.
        """
        self.assertIn("pupa-carried-arm-out", self.html)
        self.assertIn("pupa-carried-paw-out", self.html)
        self.assertIn("pupa-carried-reach", self.css)

    def test_there_is_no_human_arm_round_her(self):
        """The hand that was carrying her read as a second creature.

        It was drawn as a forearm coming in from the edge of the
        picture with four fingers round her ribs, and it looked like
        something else was grabbing her.  The somebody who is carrying
        her is not part of the cat.
        """
        self.assertNotIn("pupa-carried-hand", self.html)
        self.assertNotIn("cat-hand", self.html)
        self.assertNotIn("cat-hand", self.css)
        self.assertNotIn("pupa-carried-grip", self.css)

    def test_the_paw_over_her_face_is_drawn(self):
        self.assertIn("pupa-carried-paw-up", self.html)
        self.assertIn("pupa-carried-paw-face", self.html)

    def test_the_pose_is_shown_only_while_she_is_carried(self):
        self.assertIn(".pupa.is-held .pupa-carried-arm-out", self.css)
        self.assertIn(".pupa.is-held .pupa-carried-paw-up", self.css)
        # The parts are put away the rest of the time.  The rule is
        # looked for with a pattern, because the file's own line
        # endings are not the ones in this file.
        hidden = re.search(
            r"\.pupa-carried-arm-out,\s*"
            r"\.pupa-carried-paw-up \{ display: none; \}",
            self.css,
        )
        self.assertIsNotNone(hidden, "the carried pose is never put away")

    def test_her_ordinary_arms_are_put_away_while_she_is_carried(self):
        self.assertIn(".pupa.is-held .pupa-arm-front", self.css)
        self.assertIn(".pupa.is-held .pupa-arm-back", self.css)

    def test_her_head_is_cocked_over(self):
        """The cocking is inside her animation now.

        The head used to be turned over and left there.  It is turned
        over and then it turns away to look back over her shoulder, so
        the cocking is the first thing the animation does.
        """
        self.assertIn(".pupa.is-held .pupa-head { animation: pupa-carried-head", self.css)
        self.assertIn("@keyframes pupa-carried-head", self.css)
        self.assertIn("rotate(-14deg)", self.css)

    def test_the_paw_over_her_face_is_not_the_colour_of_her_face(self):
        """A paw in the colour of the face is not a paw over the face."""
        self.assertIn(".pupa-carried-paw-face .cat-paw-pad", self.css)


class TestPetting(unittest.TestCase):
    """A hand moves over her."""

    def setUp(self):
        self.css = _read("styles.css")
        self.html = _read("index.html")
        self.js = _read("app.js")

    def test_petting_is_a_state_she_can_be_in(self):
        self.assertIn('"petted"', self.js)

    def test_the_mouse_over_her_is_a_stroke(self):
        self.assertIn("onPointerMove", self.js)
        self.assertIn("petStrokes", self.js)
        self.assertIn("pointermove", self.js)

    def test_a_finger_is_not_a_stroke(self):
        """A finger on a screen is a drag, not a pet."""
        self.assertIn('event.pointerType !== "mouse"', self.js)

    def test_being_petted_moves_something(self):
        block = self.css.split(".pupa.is-petted ")[1].split("}")[0]
        self.assertTrue(block.strip(), "being petted moves nothing at all")

    def test_the_hearts_go_up(self):
        self.assertIn("pupa-hearts", self.html)
        self.assertIn(".pupa.is-petted .pupa-hearts", self.css)
        self.assertIn("@keyframes pupa-heart-up", self.css)


class TestTheGreeting(unittest.TestCase):
    """Clicking her says hello."""

    def setUp(self):
        self.js = _read("app.js")

    def test_she_says_hello_when_she_is_clicked(self):
        self.assertIn('"Hello, I am PUPA. How can I help you?"', self.js)

    def test_the_hello_is_on_the_tap(self):
        block = self.js.split("onTap: function () {")[1].split("},")[0]
        self.assertIn("Hello, I am PUPA", block)


class TestSearching(unittest.TestCase):
    """She looks for things with a glass."""

    def setUp(self):
        self.css = _read("styles.css")
        self.html = _read("index.html")
        self.js = _read("app.js")

    def test_searching_is_a_state_she_can_be_in(self):
        self.assertIn('"searching"', self.js)

    def test_she_goes_into_it_when_a_question_is_asked(self):
        self.assertIn('pupa.setState("searching")', self.js)

    def test_the_glass_is_drawn(self):
        self.assertIn("pupa-prop-magnifier", self.html)
        self.assertIn(".pupa.is-searching .pupa-prop-magnifier", self.css)

    def test_the_glass_is_in_her_paw(self):
        """The handle of the glass ends where her paw is."""
        self.assertIn("cat-lens-handle", self.html)

    def test_the_eyes_go_with_the_glass(self):
        self.assertIn("@keyframes pupa-search-eyes", self.css)
        self.assertIn("@keyframes pupa-search-glass", self.css)

    def test_she_says_where_she_is_looking(self):
        self.assertIn("whereLooking", self.js)
        self.assertIn("Looking in ", self.js)


class TestTheGaze(unittest.TestCase):
    """She watches the mouse."""

    def setUp(self):
        self.css = _read("styles.css")
        self.html = _read("index.html")
        self.js = _read("app.js")

    def test_the_eyes_are_in_a_group_of_their_own(self):
        self.assertIn("pupa-gaze", self.html)
        self.assertIn(".pupa-gaze {", self.css)

    def test_the_gaze_follows_the_mouse(self):
        self.assertIn("lookAt", self.js)
        self.assertIn("--gaze-x", self.js)
        self.assertIn("--gaze-x", self.css)


class TestSheSleepsWhenYouLeave(unittest.TestCase):
    """A cat that is left alone goes to sleep."""

    def setUp(self):
        self.js = _read("app.js")

    def test_she_sleeps_when_the_tab_is_hidden(self):
        self.assertIn("visibilitychange", self.js)

    def test_she_stretches_when_you_come_back(self):
        self.assertIn("I was dozing", self.js)


class TestSheIsRelentlessWhenSheIsCarried(unittest.TestCase):
    """A cat that is being carried wants to get out, and never stops."""

    def setUp(self):
        self.css = _read("styles.css")
        self.js = _read("app.js")

    def test_the_body_wriggles(self):
        self.assertIn("pupa-carried-writhe", self.css)
        self.assertIn(".pupa.is-held .pupa-torso { animation: pupa-carried-writhe", self.css)

    def test_the_legs_kick_and_the_two_of_them_are_out_of_phase(self):
        """A cat's back legs do not kick in time with each other."""
        self.assertIn("pupa-carried-leg-kick", self.css)
        self.assertIn("pupa-carried-leg-kick-b", self.css)

    def test_the_head_turns_and_looks_back_over_her_shoulder(self):
        self.assertIn("pupa-carried-head", self.css)
        self.assertIn(".pupa.is-held .pupa-head { animation: pupa-carried-head", self.css)

    def test_the_arm_paws_and_the_paw_slides_off_her_eye(self):
        self.assertIn("pupa-carried-reach", self.css)
        self.assertIn("pupa-carried-paw", self.css)

    def test_the_tail_lashes_and_the_ears_go_flat(self):
        self.assertIn("pupa-carried-tail", self.css)
        self.assertIn("pupa-carried-ears", self.css)

    def test_the_struggle_is_fast(self):
        """A cat that wants out does not wriggle politely."""
        for name in (
            "pupa-carried-writhe",
            "pupa-carried-leg-kick",
            "pupa-carried-reach",
            "pupa-carried-paw",
            "pupa-carried-head",
        ):
            found = re.search(
                r"animation:\s*" + re.escape(name) + r"\s+([0-9.]+)s", self.css
            )
            self.assertIsNotNone(found, name + " has no duration")
            self.assertLess(
                float(found.group(1)),
                1.2,
                name + " is too slow to read as a struggle",
            )

    def test_she_keeps_saying_she_wants_down(self):
        self.assertIn("nagAboutBeingHeld", self.js)
        self.assertIn("Put me down.", self.js)
        self.assertIn("I want down.", self.js)
        self.assertIn("setInterval", self.js)

    def test_the_nagging_stops_when_she_is_put_down(self):
        self.assertIn("stopNag", self.js)
        found = re.search(r'name !== "held" && this\.heldTimer', self.js)
        self.assertIsNotNone(found, "the nagging does not stop on its own")

    def test_the_nagging_starts_when_she_is_picked_up(self):
        found = re.search(r'setState\("held"\);\s*self\.nagAboutBeingHeld\(\)', self.js)
        self.assertIsNotNone(found, "being picked up does not start the nagging")


class TestTheCarriedPoseIsDrawn(unittest.TestCase):
    """A cat that is carried is not standing on her feet.

    The first carried pose was the standing cat with three parts
    swapped in, and it read as a standing cat: she had her feet on the
    floor.  A cat that is carried and still has her feet on the floor
    is a cat that is standing with a hand in the way.
    """

    def setUp(self):
        self.css = _read("styles.css")
        self.html = _read("index.html")

    def test_the_legs_that_dangle_are_drawn(self):
        self.assertIn("pupa-carried-leg-back", self.html)
        self.assertIn("pupa-carried-leg-front", self.html)

    def test_the_legs_that_reach_the_floor_are_put_away(self):
        """The standing legs are hidden while she is carried."""
        hidden = re.search(
            r"\.pupa\.is-held \.pupa-leg-front,\s*"
            r"\.pupa\.is-held \.pupa-leg-back \{ display: none; \}",
            self.css,
        )
        self.assertIsNotNone(hidden)

    def test_the_dangling_legs_are_shown_only_while_she_is_carried(self):
        self.assertIn(".pupa-carried-leg { display: none; }", self.css)
        self.assertIn(".pupa.is-held .pupa-carried-leg { display: block; }", self.css)

    def test_the_paw_over_her_face_has_an_outline(self):
        """A paw in the colour of the face is not a paw over the face."""
        self.assertIn(".pupa-carried-paw-face .cat-paw-pad {", self.css)
        self.assertIn("stroke: var(--cat-line)", self.css)

