"""Tokenisation, stemming and script handling."""

from __future__ import annotations

import unittest

from campus_pu.textproc import (
    content_tokens,
    is_bangla,
    normalize,
    sentences,
    snippet,
    stem,
    tokenize,
)


class TestTokenize(unittest.TestCase):
    def test_lowercases_and_splits(self):
        self.assertEqual(tokenize("Hello World"), ["hello", "world"])

    def test_keeps_numbers_and_codes(self):
        tokens = tokenize("What is the credit of CSE322 for student 241000001?")
        self.assertIn("cse322", tokens)
        self.assertIn("241000001", tokens)

    def test_handles_bangla(self):
        tokens = tokenize("পরীক্ষার ফলাফল কোথায় প্রকাশ করা হয়?")
        self.assertTrue(tokens)
        self.assertTrue(any(any("\u0980" <= ch <= "\u09ff" for ch in t) for t in tokens))

    def test_strips_punctuation(self):
        self.assertNotIn("!", tokenize("Hello!"))

    def test_empty_input(self):
        self.assertEqual(tokenize(""), [])
        self.assertEqual(tokenize("   "), [])

    def test_drops_very_long_tokens(self):
        self.assertEqual(tokenize("a" * 200), [])

    def test_stopword_removal(self):
        tokens = tokenize("the credit of the course", drop_stopwords=True)
        self.assertNotIn("the", tokens)
        self.assertIn("credit", tokens)


class TestStem(unittest.TestCase):
    def test_english_plural(self):
        self.assertEqual(stem("courses"), stem("course"))

    def test_english_ing(self):
        self.assertEqual(stem("registering"), stem("register"))

    def test_short_words_untouched(self):
        self.assertEqual(stem("is"), "is")
        self.assertEqual(stem("cs"), "cs")

    def test_bangla_suffix(self):
        self.assertEqual(stem("বইগুলো"), stem("বই"))


class TestNormalize(unittest.TestCase):
    def test_collapses_whitespace(self):
        self.assertEqual(normalize("  a   b  "), "a b")

    def test_bangla_danda_becomes_space(self):
        self.assertNotIn("।", normalize("ক।খ"))


class TestSentences(unittest.TestCase):
    def test_splits_on_terminator(self):
        parts = sentences("First one. Second one! Third one?")
        self.assertEqual(len(parts), 3)

    def test_bangla_danda_kept(self):
        parts = sentences("প্রথম বাক্য। দ্বিতীয় বাক্য।")
        self.assertEqual(len(parts), 2)
        self.assertTrue(parts[0].endswith("।"))

    def test_blank_input(self):
        self.assertEqual(sentences(""), [])


class TestBanglaDetection(unittest.TestCase):
    def test_detects_bangla(self):
        self.assertTrue(is_bangla("এটি একটি বাংলা বাক্য"))

    def test_ignores_english(self):
        self.assertFalse(is_bangla("This is an English sentence"))

    def test_empty(self):
        self.assertFalse(is_bangla(""))


class TestSnippet(unittest.TestCase):
    def test_short_text_unchanged(self):
        self.assertEqual(snippet("short", 50), "short")

    def test_long_text_truncated(self):
        out = snippet("word " * 200, 50)
        self.assertLessEqual(len(out), 60)
        self.assertTrue(out.endswith("..."))


class TestContentTokens(unittest.TestCase):
    def test_drops_single_characters(self):
        tokens = content_tokens("A credit is 3")
        self.assertNotIn("a", tokens)
        self.assertIn("credit", tokens)


class TestBanglaTokenisation(unittest.TestCase):
    """The Bangla path has to survive its own script."""

    def test_vowel_signs_are_not_stripped(self):
        # Bangla vowel signs are Unicode combining marks.  Stripping them
        # destroys the word: the surface form 'হয়েছে' is not 'হয়েছ'.
        self.assertEqual(tokenize("হয়েছে", stem_words=False), ["হয়েছে"])
        self.assertNotEqual(tokenize("হয়েছে", stem_words=False), ["হয়েছ"])

    def test_the_stop_word_still_matches_its_surface_form(self):
        # This is what the accent stripper broke: 'হয়েছে' lost its sign,
        # stopped matching the stop list, and survived as a content word.
        self.assertEqual(content_tokens("হয়েছে"), [])

    def test_question_words_are_stop_words(self):
        # 'কোন' (which) and 'লাগে' (needs) are question words.  Counting
        # them as content made the coverage rule fail on Bangla questions
        # the corpus does answer.
        for word in ("কোন", "লাগে", "কবে", "কেন"):
            self.assertEqual(content_tokens(word), [], word)

    def test_content_words_keep_their_shape(self):
        self.assertEqual(content_tokens("সাল"), ["সাল"])
        self.assertEqual(content_tokens("অনুষ্ঠিত"), ["অনুষ্ঠিত"])


if __name__ == "__main__":
    unittest.main()
