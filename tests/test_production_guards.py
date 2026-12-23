"""Another website cannot drive the service, and a secret is not learned."""

import os
import unittest
from types import SimpleNamespace
from unittest import mock

from campus_pu.integrations import websearch
from campus_pu.api.access import why_the_browser_request_is_refused as refused
from campus_pu.media_memory import without_secrets


def _request(method="POST", path="/knowledge/upload", **headers):
    return SimpleNamespace(method=method, url=SimpleNamespace(path=path), headers=headers)


class TestTheBrowserGuard(unittest.TestCase):
    def test_our_own_page_is_allowed(self):
        for host in ("127.0.0.1:8077", "localhost:8077", "[::1]:8077", "student.localhost:8077"):
            self.assertEqual(refused(_request(host=host, origin=f"http://{host}"), ""), "")

    def test_a_script_with_no_origin_is_allowed(self):
        self.assertEqual(refused(_request(host="127.0.0.1:8077"), ""), "")

    def test_another_site_cannot_post(self):
        for origin in ("https://evil.example", "null"):
            self.assertTrue(refused(_request(host="127.0.0.1:8077", origin=origin), ""))

    def test_a_rebound_domain_cannot_read(self):
        for host in ("evil.example:8077", "campus:8077", "192.168.1.8:8077", "localhost.evil:8077"):
            self.assertTrue(refused(_request("GET", "/chats", host=host), ""))


class TestSecretsAreNotLearned(unittest.TestCase):
    def test_a_password_in_a_config_is_hidden(self):
        text = without_secrets('"ConnectionString": "User ID=a;Password=Abc@12345;x=1"')
        self.assertNotIn("Abc@12345", text)
        self.assertIn("Password=[hidden]", text)

    def test_a_quoted_multi_word_password_is_hidden(self):
        text = without_secrets('password: "correct horse battery staple"')
        self.assertNotIn("correct horse battery staple", text)
        self.assertEqual(text, "password: [hidden]")

    def test_an_ordinary_notice_is_untouched(self):
        text = "Final exam: 18 December, Room 402. Password reset is at the ICT office."
        self.assertEqual(without_secrets(text), text)


class TestWhatLeavesTheMachine(unittest.TestCase):
    def test_without_a_key_the_web_is_off(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertFalse(websearch.enabled())

    def test_another_university_is_not_renamed_or_searched(self):
        for question in ("What is the tuition fee at BRAC University?", "NSU admission fee for CSE"):
            self.assertEqual(websearch.search_query_for(question), question)
            self.assertFalse(websearch.question_is_external(question, gap=True))

    def test_this_university_still_gets_its_name(self):
        for question in ("What is the admission fee for CSE?", "Can I transfer credits from BRAC?"):
            self.assertIn("Presidency University", websearch.search_query_for(question))
class TestAnswers(unittest.TestCase):
    def test_another_university_is_declined_but_comparisons_are_not(self):
        self.assertTrue(websearch.asks_about_another_university("What is the fee at BRAC University?"))
        for question in ("Can I transfer credits from BRAC?", "Compare the fee of PU and NSU", "What is the CSE fee?"):
            self.assertFalse(websearch.asks_about_another_university(question))

    def test_asking_what_it_can_do_is_answered(self):
        from campus_pu.greetings import detect_greeting

        self.assertIsNotNone(detect_greeting("What can you do?"))

    def test_how_to_is_not_a_record_question(self):
        from campus_pu.personal import _is_personal

        self.assertFalse(_is_personal("How do I drop a course?"))
        self.assertTrue(_is_personal("How can I see my results?"))

    def test_the_streamed_reply_is_not_blank(self):
        from campus_pu.config import Settings
        from campus_pu.grounding.answerer import GroundedAssistant

        answerer = GroundedAssistant(None, None, Settings())
        events = list(answerer.ask_stream("What is the fee at BRAC University?"))
        self.assertIn("Presidency", events[-1]["answer"]["answer"])


class TestClockAndPhoneFiles(unittest.TestCase):
    def test_the_time_is_answered_and_other_questions_are_not(self):
        from campus_pu.grounding.answerer import _clock_answer

        for question in ("What time is it?", "what is today's date", "আজ কত তারিখ?"):
            self.assertIsNotNone(_clock_answer(question))
        for question in ("What time is the CSE403 exam?", "date?", "when is the exam date"):
            self.assertIsNone(_clock_answer(question))

    def test_text_far_down_a_phone_file_is_found(self):
        from campus_pu.personal import _file_passages

        calendar = "Fall 2026 activity row\n" * 400 + "Spring 2027 classes start 9 January 2027\n"
        other = "unrelated notice\n" * 800
        lines = _file_passages(
            [{"name": "other.pdf", "text": other}, {"name": "calendar.pdf", "text": calendar}],
            "spring 2027 class start",
        )
        self.assertIn("9 January 2027", "\n".join(lines))
        self.assertLess(len("\n".join(lines)), 10000)
