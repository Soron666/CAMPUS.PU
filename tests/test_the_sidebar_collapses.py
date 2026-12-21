"""The sidebar collapses, and the choice is remembered.

On a wide screen the sidebar was a shelf that could not be closed: the
student had the shelf or the chat, not both.  The menu button was the
sidebar's toggle only under 860px, so on a desktop there was no way to
get the whole width for the answer.

So the menu button is the toggle on every screen: it collapses the
sidebar on a wide screen and opens it as a drawer on a narrow one, and
the choice on a wide screen is remembered -- a shelf that opens itself
every time the page is loaded is a shelf the student did not get to
choose.

Run:
    python run_tests.py
"""

from __future__ import annotations

import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / "campus_pu" / "api" / "web"


def css() -> str:
    return (WEB / "styles.css").read_text(encoding="utf-8")


def app_js() -> str:
    return (WEB / "app.js").read_text(encoding="utf-8")


class TestTheSidebarCollapses(unittest.TestCase):
    """The collapsed state exists, and the toggle works on every screen."""

    def test_the_collapsed_state_is_in_the_styles(self):
        text = css()
        self.assertIn("sidebar-collapsed", text)
        # The chat takes the whole width when the shelf is closed.
        self.assertIn("grid-template-columns: 0 1fr", text)

    def test_the_menu_button_is_shown_on_every_screen(self):
        text = css()
        # It used to be display:none outside the narrow-screen media
        # query; now it is the toggle everywhere.
        self.assertIn(".menu-btn { display: grid; }", text)

    def test_the_toggle_remembers_the_choice(self):
        js = app_js()
        self.assertIn("campus-pu-sidebar", js)
        self.assertIn("localStorage", js)

    def test_the_wide_screen_toggle_collapses(self):
        js = app_js()
        # The narrow branch opens the drawer; the wide branch toggles
        # the collapsed class.  Both are in the same handler.
        self.assertIn("sidebarCollapsed", js)
        self.assertIn('narrow.matches', js)
        self.assertIn('classList.toggle("sidebar-collapsed"', js)


if __name__ == "__main__":
    unittest.main()
