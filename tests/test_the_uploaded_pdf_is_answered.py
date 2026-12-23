"""Upload a PDF, then ask about it.

The claim under test: that teaching PUPA a document makes it able to
answer a question about it.  So the whole road is walked -- the file
goes up, the index is rebuilt in the background, the state of that
rebuild is watched, and then a question is asked about what was in the
file, and the answer is the file.

This is the first of the three end-to-end tests.  The other two are
"fake a SIMS sign-in, then ask about the attendance" and "delete a
chat, then reload".
"""

from __future__ import annotations

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from campus_pu.config import Settings

try:
    from fastapi.testclient import TestClient

    HAS_CLIENT = True
except Exception:  # pragma: no cover - depends on the environment
    HAS_CLIENT = False

#: What the PDF says.  The words are unusual on purpose: if the answer
#: quotes this sentence, the document really was reached.
THE_TEXT = [
    "Lecture 7 -- the Zibrandt pump protocol",
    "The Zibrandt procedure fills the reservoir at 41 cubic metres per hour.",
    "A student who asks about the Zibrandt protocol should answer with the",
    "figure 41 cubic metres per hour, and with the name of the lecture.",
]


def a_pdf(lines: list[str]) -> bytes:
    """A one-page PDF with the given lines on it."""

    body = ["BT", "/F1 12 Tf", "72 720 Td"]
    for index, line in enumerate(lines):
        if index:
            body.append("0 -20 Td")
        escaped = line.replace("\\", r"\\").replace("(", r"\(").replace(")", r"\)")
        body.append(f"({escaped}) Tj")
    body.append("ET")
    stream = "\n".join(body).encode("latin-1")

    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]

    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, payload in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n".encode() + payload + b"\nendobj\n"
    start = len(out)
    out += f"xref\n0 {len(objects) + 1}\n".encode()
    out += b"0000000000 65535 f \n"
    for offset in offsets:
        out += f"{offset:010d} 00000 n \n".encode()
    out += (
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{start}\n%%EOF\n"
    ).encode()
    return bytes(out)


@unittest.skipUnless(HAS_CLIENT, "fastapi test client is not available")
class TestTheUploadedPdfIsAnswered(unittest.TestCase):
    """The whole road, from the file to the answer."""

    def setUp(self) -> None:
        from campus_pu.corpus.pipeline import build_corpus

        # The embedding backend writes a cache folder while it runs, and
        # Windows will not remove a folder that is being written to.
        self._tmp = TemporaryDirectory(ignore_cleanup_errors=True)
        self.root = Path(self._tmp.name)
        corpus = self.root / "corpus"
        corpus.mkdir()
        (corpus / "calendar.txt").write_text(
            "The library opens at nine in the morning and closes at eight in the evening.",
            encoding="utf-8",
        )

        self.settings = Settings.from_env(root=self.root)
        self.settings.embedding_backend = "hash"
        self.settings.llm_provider = "extractive"
        build_corpus(self.settings)

        from campus_pu.api.app import create_app

        self.client = TestClient(create_app(self.settings), base_url="http://localhost")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_the_file_goes_up_and_the_index_is_rebuilt(self):
        """The upload says it is saved, and the state of the rebuild is said."""

        response = self.client.post(
            "/knowledge/upload",
            files={"file": ("zibrandt-lecture.pdf", a_pdf(THE_TEXT), "application/pdf")},
        )
        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assertTrue(body["saved"])
        self.assertEqual(body["item"]["authority"], "supplied")
        self.assertFalse(body["item"]["official"])

        # And the state of the re-index is there to be asked for.
        state = self.client.get("/knowledge").json()
        self.assertIn("reindex", state)
        self.assertIn("running", state["reindex"])
        self.assertIn("error", state["reindex"])

    def test_the_document_is_in_the_index_after_the_rebuild(self):
        self.client.post(
            "/knowledge/upload",
            files={"file": ("zibrandt-lecture.pdf", a_pdf(THE_TEXT), "application/pdf")},
        )
        for _attempt in range(120):
            state = self.client.get("/knowledge").json()
            if not state["reindex"]["running"]:
                break
        items = state["items"]
        titles = [str(item.get("title") or "") for item in items]
        self.assertIn("zibrandt lecture", titles)

    def test_the_question_about_the_file_is_answered_from_it(self):
        self.client.post(
            "/knowledge/upload",
            files={"file": ("zibrandt-lecture.pdf", a_pdf(THE_TEXT), "application/pdf")},
        )
        for _attempt in range(120):
            state = self.client.get("/knowledge").json()
            if not state["reindex"]["running"]:
                break

        response = self.client.post(
            "/ask",
            json={"question": "What does the Zibrandt protocol fill the reservoir at?"},
        )
        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assertFalse(body["refused"], body["refusal_reason"])
        self.assertIn("41 cubic metres per hour", body["answer"])
        documents = [str(source.get("document") or "") for source in body["sources"]]
        self.assertIn("zibrandt lecture", documents)


if __name__ == "__main__":
    unittest.main()
