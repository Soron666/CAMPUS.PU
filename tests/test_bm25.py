"""BM25 scoring behaviour."""

from __future__ import annotations

import unittest

from campus_pu.retrieval.bm25 import BM25Index


def make_index() -> BM25Index:
    documents = [
        ["cse322", "assignment", "credit", "3.0", "marks"],
        ["cse322", "assignment", "deadline", "submission"],
        ["hostel", "allocation", "application", "form"],
        ["library", "hours", "opening", "time"],
        ["admission", "test", "date", "schedule"],
    ]
    return BM25Index.build(documents)


class TestBM25(unittest.TestCase):
    def setUp(self):
        self.index = make_index()

    def test_scores_only_matching_documents(self):
        scores = self.index.score(["hostel", "allocation"])
        self.assertGreater(scores[2], 0)
        self.assertEqual(scores[0], 0)
        self.assertEqual(scores[3], 0)

    def test_unknown_term_scores_zero(self):
        scores = self.index.score(["quantum", "tunnelling"])
        self.assertEqual(float(scores.sum()), 0.0)

    def test_rare_term_scores_higher(self):
        """A term in one document is more informative than one in many."""

        common = self.index.idf("cse322")
        rare = self.index.idf("hostel")
        self.assertGreater(rare, common)

    def test_repeated_term_is_saturated(self):
        """Three occurrences of a term must not beat one occurrence by 3x."""

        once = self.index.score(["assignment"])
        thrice = self.index.score(["assignment", "assignment", "assignment"])
        self.assertGreater(float(thrice.max()), float(once.max()))
        self.assertLess(float(thrice.max()), float(once.max()) * 2.0)

    def test_empty_query(self):
        scores = self.index.score([])
        self.assertEqual(float(scores.sum()), 0.0)

    def test_idf_of_absent_term(self):
        self.assertEqual(self.index.idf("nonexistent"), 0.0)

    def test_explain_reports_terms(self):
        terms = self.index.explain(["hostel", "allocation"], 2)
        names = [item["term"] for item in terms]
        self.assertIn("hostel", names)
        self.assertIn("allocation", names)
        self.assertTrue(all(item["contribution"] > 0 for item in terms))

    def test_length_normalisation_prefers_shorter_documents(self):
        long_doc = ["cse322"] + ["filler"] * 40
        short_doc = ["cse322"]
        index = BM25Index.build([long_doc, short_doc])
        scores = index.score(["cse322"])
        self.assertGreater(scores[1], scores[0])

    def test_empty_corpus(self):
        index = BM25Index.build([])
        self.assertEqual(float(index.score(["anything"]).sum()), 0.0)
        self.assertEqual(index.n_docs, 0)


if __name__ == "__main__":
    unittest.main()
