"""PUPA holds the glass she is looking through.

The student said it plainly: *"make sure pupas animation is perfect
because the seacing glas looks odd and pupa is not holding it"*.

Two things were wrong with the searching glass:

* it was drawn **before** the near arm, so the arm was painted over the
  handle and the glass read as a ring floating beside her head with
  nothing holding it;
* it swept about the **middle of the picture** rather than about the
  paw that holds it, so the glass swung out of the paw as it moved.

So the glass is drawn after the arm, the handle goes down into the
paw, and the sweep is about the paw.

Run:
    python run_tests.py
"""

from __future__ import annotations

import math
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "campus_pu" / "api" / "web"

#: The view box of PUPA's picture.  It does not start at zero, and a
#: transform origin inside it is counted from its own corner -- so a
#: point of the paw is not the same number as the number in the CSS.
VIEW_BOX = (14, 0, 72, 122)


def _the_group(html: str, marker: str) -> tuple[int, str]:
    """Where a group starts, and what is in it."""

    start = html.find(marker)
    if start == -1:
        raise AssertionError(f"the group {marker} is not in the picture")
    end = html.find("</g>", start)
    return start, html[start:end]


class TestTheGlassIsHeld(unittest.TestCase):
    """The glass is in her paw."""

    def setUp(self):
        self.html = (WEB / "index.html").read_bytes().decode("utf-8")
        self.css = (WEB / "styles.css").read_bytes().decode("utf-8")

    def test_the_glass_is_drawn_after_the_arm(self):
        """The handle goes **over** the arm, so the arm cannot paint
        over the handle and leave a glass with nothing holding it."""

        arm, _ = _the_group(self.html, 'class="pupa-arm pupa-arm-front"')
        glass, _ = _the_group(self.html, "pupa-prop-magnifier")
        self.assertLess(arm, glass)

    def test_the_paw_is_where_the_handle_ends(self):
        """The end of the handle is **inside** the paw."""

        paw = re.search(
            r'<circle class="cat-paw-pad" cx="([\d.]+)" cy="([\d.]+)" r="([\d.]+)"',
            self.html,
        )
        self.assertIsNotNone(paw, "the paw that holds the glass is not in the picture")
        paw_x, paw_y, paw_r = (float(paw.group(1)), float(paw.group(2)), float(paw.group(3)))

        handle = re.search(
            r'<path class="cat-lens-handle" d="M([\d.]+) ([\d.]+) L([\d.]+) ([\d.]+)"',
            self.html,
        )
        self.assertIsNotNone(handle, "the glass has no handle")
        end_x, end_y = float(handle.group(3)), float(handle.group(4))

        distance = math.hypot(end_x - paw_x, end_y - paw_y)
        self.assertLess(
            distance,
            paw_r,
            "the handle stops short of the paw, so nothing holds the glass",
        )

    def test_the_handle_starts_at_the_glass(self):
        """The handle comes out of the lens, so the glass is a glass and
        not a ring with a stick near it."""

        lens = re.search(
            r'<circle class="cat-lens-ring" cx="([\d.]+)" cy="([\d.]+)" r="([\d.]+)"',
            self.html,
        )
        self.assertIsNotNone(lens, "the glass has no ring")
        lens_x, lens_y, lens_r = (float(lens.group(1)), float(lens.group(2)), float(lens.group(3)))

        handle = re.search(
            r'<path class="cat-lens-handle" d="M([\d.]+) ([\d.]+) L([\d.]+) ([\d.]+)"',
            self.html,
        )
        self.assertIsNotNone(handle)
        start_x, start_y = float(handle.group(1)), float(handle.group(2))

        distance = math.hypot(start_x - lens_x, start_y - lens_y)
        self.assertLessEqual(
            distance,
            lens_r,
            "the handle does not touch the glass",
        )

    def test_the_glass_is_glass_and_not_a_disc_of_paint(self):
        """It is nearly clear, and the ring around it is what the eye
        reads as the glass."""

        self.assertIn(".cat-lens-glass { fill: #eaf4f9; opacity: .55; }", self.css)
        self.assertIn(".cat-lens-ring {", self.css)

    def test_the_sweep_is_about_the_paw(self):
        """A glass that swings about its own middle flies out of the
        paw, and what the student saw was a glass floating beside her
        head."""

        paw = re.search(
            r'<circle class="cat-paw-pad" cx="([\d.]+)" cy="([\d.]+)" r="[\d.]+"',
            self.html,
        )
        self.assertIsNotNone(paw)
        paw_x, paw_y = float(paw.group(1)), float(paw.group(2))

        origin = re.search(
            r"\.pupa\.is-searching \.pupa-prop-magnifier \{.*?transform-origin:\s*([\d.]+)px\s+([\d.]+)px;",
            self.css,
            re.S,
        )
        self.assertIsNotNone(origin, "the glass has no origin to sweep about")
        css_x, css_y = float(origin.group(1)), float(origin.group(2))

        # The origin is counted from the corner of the view box, and
        # the view box does not start at zero.
        user_x = VIEW_BOX[0] + css_x
        user_y = VIEW_BOX[1] + css_y
        self.assertAlmostEqual(
            user_x,
            paw_x,
            delta=1.5,
            msg="the glass does not sweep about the paw that holds it",
        )
        self.assertAlmostEqual(user_y, paw_y, delta=1.5)

    def test_the_sweep_is_about_the_paw_and_not_about_the_picture(self):
        """The origin is the paw and not the middle of the picture."""

        origin = re.search(
            r"\.pupa\.is-searching \.pupa-prop-magnifier \{.*?transform-origin:\s*([\d.]+)px\s+([\d.]+)px;",
            self.css,
            re.S,
        )
        self.assertIsNotNone(origin)
        css_x, css_y = float(origin.group(1)), float(origin.group(2))
        middle_x = VIEW_BOX[0] + VIEW_BOX[2] / 2
        middle_y = VIEW_BOX[1] + VIEW_BOX[3] / 2
        self.assertNotAlmostEqual(css_x, middle_x - VIEW_BOX[0], delta=2)
        self.assertNotAlmostEqual(css_y, middle_y - VIEW_BOX[1], delta=2)

    def test_the_others_are_put_away(self):
        """She cannot hold a spanner and a glass at the same time."""

        block = self.css.split(".pupa.is-searching .pupa-prop-wrench,")[1].split(";")[0]
        self.assertIn("display: none", block)


if __name__ == "__main__":
    unittest.main()
