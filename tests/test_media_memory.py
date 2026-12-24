"""The files that arrive on WhatsApp, read and remembered.

Four things are checked here, and each of them would fail without the
change it belongs to:

1. **A file is read.**  A notice that arrives as a PDF, a picture or a
   spreadsheet is read with the corpus's own readers -- so a picture is
   read by OCR -- and the text is saved into the corpus as the
   student's own material, with the file's name as its title.

2. **A file is not read twice.**  A group sends the same notice to
   everybody, and the folder fills up.  A file whose size changed is a
   file whose contents changed, so that one is read again.

3. **A delivery that carries only a file is not dropped.**  Meta gives
   a delivery with a picture in it and no words at all, and the parser
   used to throw it away.

4. **The answer can reach it.**  The files that arrived are kept with
   the account's record, with an extract of what they say, so a
   question about a file is answered from the file.
"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from campus_pu.config import Settings


class MediaMemoryTest(unittest.TestCase):
    """A file that arrives is read and remembered."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.media = self.root / "media"
        self.media.mkdir(parents=True, exist_ok=True)
        self.settings = Settings.from_env(
            root=self.root,
            corpus_dir=self.root / "corpus",
        )
        # The rebuild of the index is a background thread, and on Windows
        # it holds the documents open while it reads them -- so the
        # scratch folder could not be cleaned up afterwards.  The
        # rebuild itself is not what this file is about.
        self._reindex = mock.patch(
            "campus_pu.knowledge.schedule_reindex", return_value=None
        )
        self._reindex.start()

    def tearDown(self):
        self._reindex.stop()
        self.tmp.cleanup()

    def _documents(self) -> list[Path]:
        from campus_pu.knowledge import manual_dir

        directory = manual_dir(self.settings) / "documents"
        if not directory.is_dir():
            return []
        return sorted(directory.glob("whatsapp-media-*.md"))

    def test_a_file_that_arrives_is_read_and_saved(self):
        from campus_pu import media_memory

        (self.media / "Exam Notice.txt").write_text(
            "The examination of CSE401 starts on the 18th of December.",
            encoding="utf-8",
        )
        results = media_memory.remember_arrived(self.settings, self.media)
        self.assertEqual(len(results), 1)
        self.assertTrue(results[0]["read"])

        documents = self._documents()
        self.assertEqual(len(documents), 1)
        body = documents[0].read_text(encoding="utf-8")
        self.assertIn("18th of December", body)
        self.assertIn("Exam Notice.txt", body)

        # The document says where it came from, so the answer can cite
        # it and the student can take it away again.
        meta = json.loads(
            documents[0].with_suffix(documents[0].suffix + ".meta.json").read_text(
                encoding="utf-8"
            )
        )
        self.assertEqual(meta["authority"], "supplied")
        self.assertEqual(meta["title"], "Exam Notice.txt")

    def test_a_file_is_not_read_twice(self):
        from campus_pu import media_memory

        (self.media / "notice.txt").write_text(
            "The deadline for the report is the 20th.", encoding="utf-8"
        )
        first = media_memory.remember_arrived(self.settings, self.media)
        self.assertEqual(len(first), 1)
        second = media_memory.remember_arrived(self.settings, self.media)
        self.assertEqual(second, [], "the same file was read again")
        self.assertEqual(len(self._documents()), 1)

    def test_a_file_whose_contents_changed_is_read_again(self):
        from campus_pu import media_memory

        path = self.media / "notice.txt"
        path.write_text("The deadline is the 20th.", encoding="utf-8")
        media_memory.remember_arrived(self.settings, self.media)
        path.write_text(
            "The deadline is the 22nd, not the 20th.", encoding="utf-8"
        )
        again = media_memory.remember_arrived(self.settings, self.media)
        self.assertEqual(len(again), 1)
        body = self._documents()[0].read_text(encoding="utf-8")
        self.assertIn("22nd", body)

    def test_a_file_that_cannot_be_read_is_reported_and_not_saved(self):
        from campus_pu import media_memory

        (self.media / "empty.txt").write_text("", encoding="utf-8")
        results = media_memory.remember_arrived(self.settings, self.media)
        self.assertEqual(len(results), 1)
        self.assertFalse(results[0]["read"])
        self.assertTrue(results[0]["note"])
        self.assertEqual(self._documents(), [])

    def test_the_document_name_is_safe(self):
        from campus_pu import media_memory

        name = media_memory.document_name("../../etc/passwd.pdf")
        self.assertNotIn("/", name)
        self.assertNotIn("..", name)
        self.assertTrue(name.startswith("whatsapp-media-"))

    def test_a_folder_that_is_not_there_is_not_a_failure(self):
        from campus_pu import media_memory

        self.assertEqual(
            media_memory.remember_arrived(self.settings, self.root / "nothing"), []
        )

    def test_two_files_that_share_a_stem_get_two_documents(self):
        """BSS.Bkash and BSS.Steadfast are two files, not one.

        Both used to ask for ``whatsapp-media-BSS.md`` -- the stem was
        the whole name -- so each pass found the other one missing from
        the document, read it again and rebuilt the index over and
        over, forever.  The student's chat sat under that rebuild.
        """
        from campus_pu import media_memory

        (self.media / "BSS.Bkash").write_text(
            "The bKash statement shows the fee due.", encoding="utf-8"
        )
        (self.media / "BSS.Steadfast").write_text(
            "The Steadfast sheet holds the class routine.", encoding="utf-8"
        )
        results = media_memory.remember_arrived(self.settings, self.media)
        self.assertEqual(len(results), 2)

        documents = self._documents()
        self.assertEqual(len(documents), 2, "one document per file, not per stem")
        names = sorted(document.name for document in documents)
        self.assertEqual(
            names,
            [
                "whatsapp-media-BSS.Bkash.md",
                "whatsapp-media-BSS.Steadfast.md",
            ],
        )
        bodies = "\n".join(document.read_text(encoding="utf-8") for document in documents)
        self.assertIn("bKash statement", bodies)
        self.assertIn("Steadfast sheet", bodies)

        # And the second pass remembers both: no file is read twice,
        # and no rebuild is asked for by either of them.
        second = media_memory.remember_arrived(self.settings, self.media)
        self.assertEqual(second, [], "a file already remembered was read again")


class TheDeliveryKeepsItsFileTest(unittest.TestCase):
    """A delivery that carries a file is not thrown away."""

    def test_a_picture_with_no_words_is_kept(self):
        from campus_pu.integrations import whatsapp as whatsapp_api

        payload = {
            "entry": [
                {
                    "changes": [
                        {
                            "value": {
                                "messages": [
                                    {
                                        "from": "15550001111",
                                        "timestamp": "1700000000",
                                        "context": {"id": "group-1"},
                                        "image": {
                                            "id": "media-1",
                                            "mimetype": "image/jpeg",
                                            "caption": "the notice",
                                        },
                                    }
                                ]
                            }
                        }
                    ]
                }
            ]
        }
        messages = whatsapp_api.CloudApi.parse_incoming(payload)
        self.assertEqual(len(messages), 1)
        media = messages[0]["media"]
        self.assertEqual(media["id"], "media-1")
        self.assertEqual(media["kind"], "image")
        self.assertEqual(media["caption"], "the notice")

    def test_the_file_is_fetched_by_following_the_link(self):
        from campus_pu.integrations import whatsapp as whatsapp_api

        class _Answer:
            def __init__(self, payload: bytes, headers: dict):
                self._payload = payload
                self.headers = headers

            def read(self) -> bytes:
                return self._payload

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        answers = [
            _Answer(json.dumps({"url": "https://example.test/file/notice.pdf"}).encode(), {}),
            _Answer(b"%PDF-1.4 the file", {"Content-Type": "application/pdf"}),
        ]

        def fake_urlopen(request, timeout=0):
            return answers.pop(0)

        api = whatsapp_api.CloudApi(
            phone_number_id="123", access_token="a-token"
        )
        with mock.patch("urllib.request.urlopen", side_effect=fake_urlopen):
            data, name, mime = api.download_media("media-1")
        self.assertEqual(data, b"%PDF-1.4 the file")
        self.assertEqual(name, "notice.pdf")
        self.assertEqual(mime, "application/pdf")


class TheRefresherRemembersTest(unittest.TestCase):
    """The refresher reads the folder and keeps what it read."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.media = self.root / "media"
        self.media.mkdir(parents=True, exist_ok=True)
        self.settings = Settings.from_env(
            root=self.root,
            corpus_dir=self.root / "corpus",
        )
        self._reindex = mock.patch(
            "campus_pu.knowledge.schedule_reindex", return_value=None
        )
        self._reindex.start()
        records: dict = {}
        self.records = records

        class _User:
            id = 1

        self.user = _User()
        owner = self.user

        class _Store:
            def get_record(self, user, key):
                return records.get(key)

            def set_record(self, user, key, payload):
                records[key] = payload

            def connector_for(self, user, name):
                return None

            def phone_owner(self):
                # The phone is read for the account that owns it, so the
                # store has to say whose phone this is.
                return owner

        self.store = _Store()

        class _Link:
            media_dir = self.media

            def new_messages(self):
                return []

        self.link = _Link()

    def tearDown(self):
        self._reindex.stop()
        self.tmp.cleanup()

    def test_the_files_are_read_and_kept_with_the_record(self):
        from campus_pu.refresh import Refresher

        (self.media / "notice.txt").write_text(
            "The lab report is due on the 30th.", encoding="utf-8"
        )
        refresher = Refresher(
            store_factory=lambda: self.store,
            resolver_factory=lambda user: None,
            settings=self.settings,
            whatsapp_link=self.link,
        )
        refresher._reindex = lambda: None
        payload = refresher._refresh_whatsapp_link(self.user, None)
        self.assertIsNotNone(payload)
        media = payload["payload"]["media"]
        self.assertEqual(len(media), 1)
        self.assertEqual(media[0]["name"], "notice.txt")
        self.assertIn("30th", media[0]["text"])

    def test_nothing_arriving_is_nothing_stored(self):
        from campus_pu.refresh import Refresher

        refresher = Refresher(
            store_factory=lambda: self.store,
            resolver_factory=lambda user: None,
            settings=self.settings,
            whatsapp_link=self.link,
        )
        self.assertIsNone(refresher._refresh_whatsapp_link(self.user, None))


class TheAnswerCanReachTheFileTest(unittest.TestCase):
    """The WhatsApp passage carries the files that arrived."""

    def test_the_files_are_in_the_passage(self):
        import time

        from campus_pu.personal import PersonalResolver

        class _Store:
            def connector_for(self, user, name):
                return None

            def get_record(self, user, key):
                if key == "whatsapp":
                    return {
                        "messages": [
                            {
                                "id": "m1",
                                "from": "A",
                                "group": "CSE471-17",
                                "text": "the notice is attached",
                                "timestamp": "2026-11-29T10:00:00Z",
                                "media_name": "notice.txt",
                            }
                        ],
                        "media": [
                            {
                                "name": "notice.txt",
                                "kind": "text",
                                "read": True,
                                "text": "The exam is on the 18th.",
                            }
                        ],
                        "_fetched_at": time.time(),
                    }
                return None

        class _User:
            id = 1
            email = "a@example.com"

        resolver = PersonalResolver(
            account_store=_Store(),
            user=_User(),
            settings=None,
        )
        context = resolver.collect("what was said in the group?")
        texts = "\n".join(source.text for source in context.sources)
        self.assertIn("notice.txt", texts)
        self.assertIn("18th", texts)


class TestWhatsAppFilesAreStoredAsKnowledge(unittest.TestCase):
    """PDF, DOC, XLS and PNG files become searchable WhatsApp knowledge."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.media = self.root / "media"
        self.media.mkdir(parents=True, exist_ok=True)
        self.settings = Settings.from_env(
            root=self.root,
            corpus_dir=self.root / "corpus",
        )
        self._reindex = mock.patch(
            "campus_pu.knowledge.schedule_reindex", return_value=None
        )
        self._reindex.start()

    def tearDown(self):
        self._reindex.stop()
        self.tmp.cleanup()

    def _documents(self):
        from campus_pu.knowledge import manual_dir

        directory = manual_dir(self.settings) / "documents"
        return sorted(directory.glob("whatsapp-media-*.md")) if directory.is_dir() else []

    def test_pdf_doc_png_and_ocr_files_are_stored_as_corpus_material(self):
        from campus_pu import media_memory
        from campus_pu.corpus.pipeline import build_corpus
        from campus_pu.corpus.store import IndexStore
        from campus_pu.retrieval.hybrid import HybridRetriever

        (self.media / "exam notice.pdf").write_bytes(
            b"%PDF-1.4\n1 0 obj<</Type/Catalog>>endobj\n"
            b"trailer<</Root 1 0 R>>\n%%EOF"
        )
        (self.media / "lecture notice.docx").write_bytes(
            b"PK\x03\x04not really a docx but readable enough for the test"
        )
        (self.media / "marks sheet.xlsx").write_bytes(
            b"PK\x03\x04not really a spreadsheet but readable enough for the test"
        )
        (self.media / "noticeboard.png").write_bytes(
            b"\x89PNG\r\n\x1a\nnot really a png but readable enough for the test"
        )
        with mock.patch(
            "campus_pu.corpus.loaders.load_document",
            return_value=type(
                "Loaded",
                (),
                {
                    "text": "CSE401 exam is on 18 December in room 324.",
                    "page_count": 1,
                },
            )(),
        ):
            results = media_memory.remember_arrived(self.settings, self.media)
            build_corpus(self.settings)

        self.assertEqual(len(results), 4)
        self.assertTrue(all(item["read"] for item in results))
        self.assertEqual(
            {item["kind"] for item in results},
            {"pdf", "document", "spreadsheet", "image"},
        )
        self.assertEqual(len(self._documents()), 4)
        bodies = "\n".join(document.read_text(encoding="utf-8") for document in self._documents())
        self.assertIn("exam notice.pdf", bodies)
        self.assertIn("lecture notice.docx", bodies)
        self.assertIn("marks sheet.xlsx", bodies)
        self.assertIn("noticeboard.png", bodies)

        index = IndexStore(self.settings).load()
        retriever = HybridRetriever(index, self.settings)
        found = retriever.search("CSE401 exam room December")
        texts = "\n".join(
            hit.chunk.text for hit in found.hits + found.heading_matches
        )
        self.assertIn("CSE401", texts)
        self.assertIn("room 324", texts)

    def test_a_file_keeps_its_whatsapp_sender_group_and_sent_time(self):
        from campus_pu.personal import _file_passages

        lines = _file_passages(
            [
                {
                    "name": "exam notice.pdf",
                    "kind": "pdf",
                    "text": "The CSE401 exam is on 18 December.",
                    "from": "Ms. Rahman",
                    "group": "CSE401-17",
                    "timestamp": "2026-12-24T10:30:00+06:00",
                }
            ],
            "when is the CSE401 exam?",
        )
        joined = "\n".join(lines)
        self.assertIn("File: exam notice.pdf", joined)
        self.assertIn("Sent from: Ms. Rahman", joined)
        self.assertIn("Group: CSE401-17", joined)
        self.assertIn("Sent at: 2026-12-24T10:30:00+06:00", joined)
        self.assertIn("Source: pdf", joined)



class TestMediaTextBackfillTest(unittest.TestCase):
    """An old record whose media entry holds only a name is filled in
    from the corpus document, so the answer reaches the file's text."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.media = self.root / "media"
        self.media.mkdir(parents=True, exist_ok=True)
        self.corpus_dir = self.root / "corpus"
        self.corpus_dir.mkdir(parents=True, exist_ok=True)
        self.settings = Settings.from_env(
            root=self.root,
            corpus_dir=self.corpus_dir,
        )
        self._reindex = mock.patch(
            "campus_pu.knowledge.schedule_reindex", return_value=None
        )
        self._reindex.start()

    def tearDown(self):
        self._reindex.stop()
        self.tmp.cleanup()

    def test_media_entry_without_text_is_backfilled_from_corpus(self):
        from campus_pu import media_memory
        from campus_pu.personal import PersonalResolver
        import time

        # A file arrived and was read into the corpus on an earlier pass.
        (self.media / "notice.txt").write_text(
            "The lab report is due on the 30th.", encoding="utf-8"
        )
        media_memory.remember_arrived(self.settings, self.media)

        # The account's record was written by an older build: it holds
        # the file's name but not its text.
        class _Store:
            def connector_for(self, user, name):
                return None

            def get_record(self, user, key):
                if key == "whatsapp":
                    return {
                        "messages": [],
                        "media": [
                            {
                                "name": "notice.txt",
                                "kind": "text",
                                "read": True,
                            }
                        ],
                        "_fetched_at": time.time(),
                    }
                return None

        class _User:
            id = 1
            email = "a@example.com"

        resolver = PersonalResolver(
            account_store=_Store(),
            user=_User(),
            settings=self.settings,
        )
        context = resolver.collect("what did the group say?")
        texts = chr(10).join(source.text for source in context.sources)
        self.assertIn("notice.txt", texts)
        self.assertIn("30th", texts)


if __name__ == "__main__":
    unittest.main()
