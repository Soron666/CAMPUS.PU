"""The page says what the assistant is doing, and when it said it.

Two things a student cannot get from an answer alone, and both are the
difference between an assistant that looks finished and one that looks
*working*:

* **Is it alive?**  A working assistant and a dead one answer the same
  way -- both look finished.  So the page carries a live bar that says
  what it hears from the service: reading, or the truth when it is not.
* **When was this asked?**  A thread without a clock is a list, not a
  record.  Every message carries the moment it was made, on the face of
  it and in full in the tooltip.

These are static checks on the files the browser loads, for the same
reason as the web-assets tests: a page that looks right in the source
can still fail in the browser, and the failure is invisible unless
something looks at the files.
"""

from __future__ import annotations

import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / "campus_pu" / "api" / "web"


def _read(name):
    return (WEB / name).read_text(encoding="utf-8")


class TestTheLiveBar(unittest.TestCase):
    """The page tells the student whether the assistant is working."""

    def test_the_bar_is_in_the_page(self):
        html = _read("index.html")
        for piece in ("liveBar", "liveDot", "liveText"):
            self.assertIn(piece, html, piece + " is not in the page")

    def test_the_bar_is_announced_to_a_screen_reader(self):
        # A status that is only a colour is a status half the students
        # cannot read, so it is a live region with words in it.
        html = _read("index.html")
        self.assertIn('role="status"', html)
        self.assertIn('aria-live="polite"', html)

    def test_the_bar_has_a_state_for_each_answer(self):
        css = _read("styles.css")
        for state in (".live-bar.live", ".live-bar.stale"):
            self.assertIn(state, css, state + " has no styling")

    def test_the_bar_falls_back_when_motion_is_refused(self):
        # A pulsing dot is motion, and a student who asked for less of
        # it should not be given more of it.
        css = _read("styles.css")
        at = css.index("@media (prefers-reduced-motion: reduce)")
        self.assertIn(".live-bar.live .live-dot", css[at:at + 400])
        self.assertIn("animation: none", css[at:at + 400])

    def test_the_bar_survives_a_phone(self):
        # The words collapse and the dot stays, because a status is a
        # status and not a sentence.
        self.assertIn(".live-bar .live-text { display: none; }", _read("styles.css"))

    def test_the_page_asks_the_service_rather_than_guessing(self):
        self.assertIn('"/api/live"', _read("app.js"))

    def test_the_bar_stops_when_the_page_is_hidden(self):
        # A pulse nobody is looking at is paint spent on nothing.
        js = _read("app.js")
        at = js.index("function pollLive")
        self.assertIn("document.hidden", js[at:at + 400])

    def test_the_bar_is_started_at_boot(self):
        self.assertIn("watchLive();", _read("app.js"))

    def test_the_three_pieces_are_looked_up(self):
        # An element that is written to and never found is a bar that
        # is never shown: the id has to be resolved, not assumed.
        js = _read("app.js")
        for piece in ("liveBar", "liveDot", "liveText"):
            self.assertIn("getElementById(\"%s\")" % piece, js, piece)


class TestTheStamps(unittest.TestCase):
    """Every message carries the moment it was made."""

    def test_both_kinds_of_message_are_stamped(self):
        js = _read("app.js")
        for maker in ("function addUserMessage", "function addBotMessage"):
            at = js.index(maker)
            self.assertIn("msg-time", js[at:at + 700], maker + " is not stamped")

    def test_the_stamp_carries_a_clock_and_a_moment(self):
        js = _read("app.js")
        for helper in ("function timeOfDay", "function fullMoment", "function stamp"):
            self.assertIn(helper, js, helper + " is missing")

    def test_the_stamp_writes_words_and_not_only_a_tooltip(self):
        # A stamp whose visible text is empty is a gap in the thread.
        js = _read("app.js")
        at = js.index("function stamp")
        window = js[at:at + 900]
        self.assertIn("node.textContent = timeOfDay(d);", window)
        self.assertIn("node.title = fullMoment(d);", window)

    def test_saved_history_uses_the_original_turn_time(self):
        js = _read("app.js")
        self.assertIn("addUserMessage(turn.question, turn.question_at, true)", js)
        self.assertIn("addBotMessage(turn.answer_at, true)", js)

    def test_legacy_history_does_not_get_a_fabricated_time(self):
        js = _read("app.js")
        self.assertIn("time not saved", js)
        self.assertIn("conversation was saved before message timestamps were recorded", js)

    def test_the_stamp_is_machine_readable(self):
        self.assertIn('node.setAttribute("datetime"', _read("app.js"))

    def test_the_stamps_are_styled(self):
        css = _read("styles.css")
        self.assertIn(".msg-time", css)
        self.assertIn(".user-name", css)


if __name__ == "__main__":
    unittest.main()
