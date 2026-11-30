"""The speed and interface polish: provider selection, warm-up, loading stages.

There is no local model server any more, so the "warm-up" this file used
to test -- loading a model into a local server's memory -- is gone.  What
is left is the choice of backend, which is the decision the warm-up used
to hang on: which provider actually answers, and what it sends Google.
"""

from __future__ import annotations

import os
import unittest
from pathlib import Path
from unittest import mock

from campus_pu.config import Settings

WEB = Path(__file__).resolve().parent.parent / "campus_pu" / "api" / "web"


class TestProviderSelection(unittest.TestCase):
    def test_the_defaults_are_explicit(self):
        settings = Settings()
        self.assertEqual(settings.llm_provider, "auto")
        self.assertEqual(settings.llm_max_tokens, 1500)
        self.assertTrue(settings.warmup)

    def test_auto_asks_for_gemini_when_a_key_is_configured(self):
        from campus_pu.llm.provider import build_provider

        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": "test-key"}):
            provider = build_provider(Settings.from_env(llm_provider="auto"))
        self.assertEqual(provider.name, "gemini")
        self.assertTrue(provider.available())

    def test_auto_falls_back_to_the_offline_answerer_without_a_key(self):
        from campus_pu.llm.provider import build_provider

        with mock.patch.dict(os.environ, {}, clear=True):
            provider = build_provider(Settings.from_env(llm_provider="auto"))
        self.assertEqual(provider.name, "extractive")

    def test_the_answer_body_carries_the_configured_token_cap(self):
        from campus_pu.llm.http_providers import GeminiProvider

        provider = GeminiProvider(model="gemini-2.5-flash", api_key="k")
        body = provider._body("q", "sys", 0.1, 1500)
        self.assertEqual(body["generationConfig"]["maxOutputTokens"], 1500)
        # Thinking is off, so the cap is spent on the answer rather than
        # on the model's private reasoning.
        self.assertEqual(
            body["generationConfig"]["thinkingConfig"], {"thinkingBudget": 0}
        )


class TestLoadingStagesAreShipped(unittest.TestCase):
    def test_the_page_has_the_welcome_badges(self):
        self.assertIn("welcome-badges", (WEB / "index.html").read_text(encoding="utf-8"))

    def test_the_script_shows_a_stage_before_the_first_word(self):
        js = (WEB / "app.js").read_text(encoding="utf-8")
        self.assertIn("stage-text", js)
        self.assertIn("Reading ", js)

    def test_the_stylesheet_has_the_skeleton_and_the_preview(self):
        css = (WEB / "styles.css").read_text(encoding="utf-8")
        self.assertIn(".skeleton", css)
        self.assertIn(".cite-pop", css)


if __name__ == "__main__":
    unittest.main()
