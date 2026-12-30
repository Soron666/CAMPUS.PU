"""Safety and provenance checks for the official-site PDF crawler."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import seed_corpus


class _Response:
    def __init__(self, data: bytes, status: int = 200, final_url: str | None = None) -> None:
        self.data = data
        self.status = status
        self.final_url = final_url
        self.limit: int | None = None

    def geturl(self) -> str | None:
        return self.final_url

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self, limit: int = -1) -> bytes:
        self.limit = limit
        return self.data[:limit] if limit >= 0 else self.data


class TestOfficialPdfCrawl(unittest.TestCase):
    def test_only_the_verified_asset_host_is_an_official_pdf(self):
        self.assertTrue(seed_corpus.is_official_pdf_url("https://pu.edu.bd/docs/calendar.pdf"))
        self.assertTrue(seed_corpus.is_official_pdf_url("https://www.pu.edu.bd/docs/calendar.PDF?download=1"))
        self.assertFalse(seed_corpus.is_official_pdf_url("https://evilpu.edu.bd/calendar.pdf"))
        self.assertFalse(seed_corpus.is_official_pdf_url("https://other.example/calendar.pdf"))

    def test_pdf_fetch_refuses_unverified_hosts_before_network_access(self):
        with patch.object(seed_corpus.urllib.request, "urlopen") as opened:
            status, data = seed_corpus.fetch_pdf("https://evil.example/calendar.pdf")
        self.assertEqual((status, data), (403, b""))
        opened.assert_not_called()

    def test_pdf_fetch_accepts_a_signature_checked_bounded_response(self):
        response = _Response(b"%PDF-1.7 sample")
        with patch.object(seed_corpus, "MAX_PDF_BYTES", 64), patch.object(
            seed_corpus.urllib.request, "urlopen", return_value=response
        ):
            status, data = seed_corpus.fetch_pdf("https://pu.edu.bd/calendar.pdf")
        self.assertEqual(status, 200)
        self.assertTrue(data.startswith(b"%PDF-"))
        self.assertEqual(response.limit, 65)

    def test_pdf_fetch_rejects_a_redirect_to_an_unverified_host(self):
        response = _Response(
            b"%PDF-1.7 sample", final_url="https://evil.example/redirected.pdf"
        )
        with patch.object(seed_corpus, "MAX_PDF_BYTES", 64), patch.object(
            seed_corpus.urllib.request, "urlopen", return_value=response
        ):
            status, data = seed_corpus.fetch_pdf("https://pu.edu.bd/calendar.pdf")
        self.assertEqual((status, data), (403, b""))
        self.assertIsNone(response.limit, "a rejected redirect must not be read")

    def test_pdf_fetch_rejects_non_pdf_and_over_limit_bodies(self):
        with patch.object(seed_corpus, "MAX_PDF_BYTES", 64), patch.object(
            seed_corpus.urllib.request, "urlopen", return_value=_Response(b"not a pdf")
        ):
            bad_status, bad_data = seed_corpus.fetch_pdf("https://pu.edu.bd/calendar.pdf")
        with patch.object(seed_corpus, "MAX_PDF_BYTES", 6), patch.object(
            seed_corpus.urllib.request, "urlopen", return_value=_Response(b"%PDF-12345")
        ):
            large_status, large_data = seed_corpus.fetch_pdf("https://pu.edu.bd/calendar.pdf")
        self.assertEqual((bad_status, bad_data), (415, b""))
        self.assertEqual((large_status, large_data), (413, b""))

    def test_crawl_queues_only_verified_official_pdf_links(self):
        html = (
            '<html><title>Calendar</title><a href="https://pu.edu.bd/files/calendar.pdf">PDF</a>'
            '<a href="https://evil.example/files/calendar.pdf">external PDF</a>'
            '<a href="https://evil.example/page">external page</a></html>'
        )
        with tempfile.TemporaryDirectory() as tmp, patch.object(
            seed_corpus, "SEED_URLS", ["https://www.presidency.edu.bd/"]
        ), patch.object(seed_corpus, "PRIORITY_PATHS", []), patch.object(
            seed_corpus, "fetch", return_value=(200, html)
        ), patch.object(seed_corpus, "fetch_pdf", return_value=(200, b"%PDF-1.7 sample")) as pdf:
            result = seed_corpus.crawl(2, 1, 0, Path(tmp))
        self.assertEqual(len(result["saved"]), 2)
        pdf.assert_called_once_with("https://pu.edu.bd/files/calendar.pdf")
        self.assertTrue(any(path.endswith(".pdf") for path in result["saved"]))

    def test_saved_pdf_metadata_keeps_its_source_url_and_authority(self):
        with tempfile.TemporaryDirectory() as tmp:
            path, meta = seed_corpus.save_pdf(
                b"%PDF-1.7 sample", "https://pu.edu.bd/files/academic-calendar.pdf", Path(tmp)
            )
            self.assertTrue(path.exists())
            self.assertTrue(meta.exists())
            self.assertIn("academic calendar", meta.read_text(encoding="utf-8").lower())
            self.assertIn("https://pu.edu.bd/files/academic-calendar.pdf", meta.read_text(encoding="utf-8"))
            self.assertIn('"authority": "official"', meta.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
