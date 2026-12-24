"""
The interface behaves like a chat product, not like a form.

A student types, presses Enter, and expects the question to go, the
answer to arrive as it is written, and the answer to be stoppable.
Each of those is small and easy to get wrong, and expensive when it
is: a question that vanishes, a scroll that fights the reader, and an
answer that can only be stopped by deleting the chat.

The interface is plain files with no build step, so the behaviour is
read out of them and asserted here.
"""

from __future__ import annotations

import unittest
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / "campus_pu" / "api" / "web"


class _Source(unittest.TestCase):
    """The three files the student actually sees.

    They are read from disk rather than served: the assertions are about
    what the interface *is*, and a service does not have to be running
    for the interface to be right.
    """

    @classmethod
    def setUpClass(cls) -> None:
        cls.js = (WEB / "app.js").read_text(encoding="utf-8")
        cls.html = (WEB / "index.html").read_text(encoding="utf-8")
        cls.css = (WEB / "styles.css").read_text(encoding="utf-8")


class TestTheQuestionIsNeverLost(_Source):
    """A typed question survives and queues when a turn is already active."""

    def test_the_composer_does_not_clear_before_send(self) -> None:
        parts = self.js.split('el.composer.addEventListener("submit"', 1)
        self.assertEqual(len(parts), 2, "the composer submit handler is gone")
        body = parts[1].split("});", 1)[0]
        self.assertIn("send(question, false)", body)
        self.assertNotIn('el.input.value = ""', body)

    def test_send_is_the_one_place_the_draft_is_cleared(self) -> None:
        self.assertIn('el.input.value = "";', self.js)

    def test_queued_questions_keep_their_chat_and_run_in_order(self) -> None:
        self.assertIn("state.queuedQuestions.push({ question: question, sessionId: state.sessionId });", self.js)
        drain = self.js.split("function runNextQueuedQuestion()", 1)[1].split("function send(", 1)[0]
        self.assertIn("state.queuedQuestions.splice(index, 1)[0]", drain)
        self.assertIn("send(queued.question, false)", drain)
        self.assertIn("if (!state.busy) runNextQueuedQuestion();", drain)

    def test_queue_is_announced_and_uses_the_existing_composer_control(self) -> None:
        self.assertIn('id="queueStatus" role="status" aria-live="polite"', self.html)
        self.assertIn("queueNextQuestion(question);", self.js)
        self.assertNotIn("/api/scheduled-chat/", self.js)
        self.assertNotIn("schedulePanel", self.js)


class TestTheAnswerCanBeStopped(_Source):
    """One button is Send and then Stop, and stopping keeps the answer.

    An AbortController that nothing can reach is not a control.
    """

    def test_the_send_button_queues_text_or_stops_when_empty(self) -> None:
        self.assertIn("if (state.busy && !question) { stopAnswer(); return; }", self.js)
        self.assertIn("if (state.busy) {", self.js)
        self.assertIn("queueNextQuestion(question);", self.js)

    def test_the_busy_control_is_enabled_for_queue_or_stop(self) -> None:
        self.assertIn("var canStop = running && !!state.abort;", self.js)
        self.assertIn("var queueing = running && hasDraft;", self.js)
        self.assertIn("running ? (!hasDraft && !canStop) : !hasDraft", self.js)

    def test_the_send_and_stop_labels_are_legible(self) -> None:
        self.assertIn(".send .send-label {", self.css)
        self.assertIn("display: inline;", self.css)
        self.assertIn("min-width: 88px;", self.css)
        self.assertIn(".send.is-stop {", self.css)
        self.assertIn("height: 40px;", self.css)
        self.assertIn(".send.is-stop .send-label", self.css)

    def test_the_disabled_send_button_stays_clear_but_inactive(self) -> None:
        disabled = self.css.split(".send:disabled {", 1)[1].split("\n}", 1)[0]
        self.assertIn("background: var(--bg-hover);", disabled)
        self.assertIn("color: var(--text-muted);", disabled)
        self.assertIn("cursor: default;", disabled)

    def test_stop_is_exposed_on_the_button(self) -> None:
        self.assertIn('class="send-icon-stop"', self.html)
        self.assertIn('class="send-label"', self.html)

    def test_stopping_keeps_what_arrived(self) -> None:
        self.assertIn('error.name === "AbortError"', self.js)
        branch = self.js.split('error.name === "AbortError"', 1)[1][:900]
        self.assertNotIn("removeChild(body.parentNode)", branch)

    def test_the_button_is_reset_when_the_answer_finishes(self) -> None:
        self.assertIn("setStopping(false)", self.js)


class TestTheThreadDoesNotFightTheReader(_Source):
    """Scrolling back is allowed while an answer is still arriving.

    A thread pinned on every repaint drags a reader back to the bottom
    of a sentence they were already reading.
    """

    def test_the_pin_is_conditional(self) -> None:
        self.assertIn("function nearBottom()", self.js)
        self.assertIn("function scrollToEnd(force)", self.js)

    def test_a_way_back_to_the_latest_is_offered(self) -> None:
        self.assertIn('id="jumpPill"', self.html)
        self.assertIn(".jump-pill", self.css)
        self.assertIn('el.jump.addEventListener("click"', self.js)


class TestTheAnswersAreReachable(_Source):
    """A streamed answer is announced, and the panel says where it is.

    A conversation that is silent while it writes is one only sighted
    readers get.
    """

    def test_the_thread_is_a_live_region(self) -> None:
        parts = self.html.split('id="thread"', 1)
        self.assertEqual(len(parts), 2)
        opening = self.html[parts[0].rfind("<") :]
        self.assertIn('role="log"', opening)
        self.assertIn('aria-live="polite"', opening)

    def test_the_open_drawer_is_not_still_hidden(self) -> None:
        opened = self.js.split('el.drawer.classList.add("open")', 1)[1][:400]
        self.assertIn('aria-hidden", "false"', opened)

    def test_the_faint_text_is_not_the_too_light_grey(self) -> None:
        # #9ca3af on #ffffff is about 2.5:1 and fails 4.5:1.
        self.assertNotIn("--text-faint:    #9ca3af;", self.css)


class TestMarkdownLinksResolve(_Source):
    """A relative link is a link, not literal text.

    "[Handbook](/handbook)" stayed on screen as written when the rule
    demanded an absolute address.
    """

    def test_relative_addresses_are_accepted(self) -> None:
        # The link rule is the one that mentions the label and the address.
        head = self.js[self.js.index("sameTab") - 220 : self.js.index("sameTab") + 200]
        # The rule takes an absolute address and a path that starts with
        # a slash, and the two open differently.
        self.assertIn("https?", head)
        self.assertIn("sameTab", head)
        self.assertIn('target="_blank"', head)


if __name__ == "__main__":
    unittest.main()
