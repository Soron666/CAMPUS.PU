"""The two collectors: the university website and the Facebook page.

They are the sources the capstone paper collects (arXiv:2511.04172,
section III-A), and the rules they follow are the ones the paper
describes:

* a page is **hashed** with SHA-256, and the hash decides whether
  anything changed;
* a page that has **not** changed produces no new document and no new
  version;
* a page that **has** changed produces a new document, and the earlier
  text is kept as a version;
* what was collected is kept in the **student's own profile**.
"""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

from campus_pu.config import Settings
from campus_pu.integrations import facebook as facebook_api
from campus_pu.integrations import web as web_api


class TestTheHash(unittest.TestCase):
    def test_the_same_text_hashes_the_same_way(self):
        self.assertEqual(
            web_api.content_hash("Hello world"), web_api.content_hash("Hello world")
        )

    def test_whitespace_does_not_make_a_page_new(self):
        """A page that only changed its line wrapping has not changed."""

        self.assertEqual(
            web_api.content_hash("Hello  \n world"), web_api.content_hash("Hello world")
        )

    def test_different_text_hashes_differently(self):
        self.assertNotEqual(
            web_api.content_hash("Hello world"), web_api.content_hash("Hello there")
        )


class TestTheWebsiteCollector(unittest.TestCase):
    """The collector, without the network."""

    def _page(self, url: str, text: str) -> web_api.Page:
        return web_api.Page(
            url=url,
            title="A page",
            text=text,
            html=f"<html><body>{text}</body></html>",
            sha256=web_api.content_hash(text),
        )

    def test_a_slug_is_the_same_on_every_machine(self):
        self.assertEqual(
            web_api.page_slug("https://www.presidency.edu.bd/about/accreditation"),
            "presidency-edu-bd-about-accreditation",
        )

    def test_a_page_is_written_with_its_provenance(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            page = self._page("https://www.presidency.edu.bd/x", "Hello")
            where = web_api.save_page(page, root / "corpus", root=root)
            self.assertTrue(where.endswith("x.html"), where)
            meta = json.loads((root / where).with_suffix(".html.meta.json").read_text(encoding="utf-8"))
            self.assertEqual(meta["url"], "https://www.presidency.edu.bd/x")
            self.assertEqual(meta["authority"], "official")
            self.assertIn("retrieved_at", meta)

    def test_an_unchanged_page_is_not_written_again(self):
        """The hash is what says a page has not changed."""

        with TemporaryDirectory() as folder:
            root = Path(folder)
            url = "https://www.presidency.edu.bd/x"
            digest = web_api.content_hash("Hello")
            previous = {
                "pages": {
                    url: {
                        "url": url,
                        "title": "A page",
                        "sha256": digest,
                        "text": "Hello",
                        "document": "corpus/web/x.html",
                    }
                }
            }
            with mock.patch.object(web_api, "fetch_page", return_value=self._page(url, "Hello")):
                pages, changed = web_api.collect(
                    [url], corpus_dir=root / "corpus", root=root, previous=previous
                )
            self.assertEqual(changed, [], "the page has not changed")
            self.assertEqual(pages[0].document, "corpus/web/x.html")

    def test_a_changed_page_is_reported_as_changed(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            url = "https://www.presidency.edu.bd/x"
            previous = {
                "pages": {url: {"url": url, "title": "A page", "sha256": "the-old-hash"}}
            }
            with mock.patch.object(web_api, "fetch_page", return_value=self._page(url, "Hello")):
                pages, changed = web_api.collect(
                    [url], corpus_dir=root / "corpus", root=root, previous=previous
                )
            self.assertEqual(changed, [url])
            self.assertTrue(pages[0].ok)

    def test_the_record_keeps_the_earlier_version(self):
        """A changed page keeps the text it had before."""

        url = "https://www.presidency.edu.bd/x"
        previous = {
            "pages": {
                url: {
                    "url": url,
                    "title": "A page",
                    "sha256": "the-old-hash",
                    "fetched_at": "2026-11-01T00:00:00+00:00",
                    "text": "the old text",
                }
            }
        }
        page = self._page(url, "the new text")
        record = web_api.record_payload([page], previous)

        entry = record["pages"][url]
        self.assertEqual(entry["sha256"], web_api.content_hash("the new text"))
        versions = record["versions"][url]
        self.assertEqual(len(versions), 1)
        self.assertEqual(versions[0]["text"], "the old text")
        self.assertEqual(versions[0]["sha256"], "the-old-hash")

    def test_an_unchanged_page_adds_no_version(self):
        url = "https://www.presidency.edu.bd/x"
        digest = web_api.content_hash("Hello")
        previous = {
            "pages": {url: {"url": url, "title": "A page", "sha256": digest, "text": "Hello"}}
        }
        record = web_api.record_payload([self._page(url, "Hello")], previous)
        self.assertEqual(record.get("versions", {}).get(url, []), [])

    def test_a_failed_page_keeps_what_was_known_about_it(self):
        """A page that cannot be fetched is not a page that lost its data."""

        url = "https://www.presidency.edu.bd/x"
        previous = {
            "pages": {url: {"url": url, "title": "A page", "sha256": "abc", "text": "Hello"}}
        }
        failed = web_api.Page(url=url, error="HTTP 500", status=500)
        record = web_api.record_payload([failed], previous)
        self.assertIn(url, record["pages"])
        self.assertEqual(record["pages"][url]["sha256"], "abc")

    def test_the_default_pages_are_the_university_and_the_department(self):
        self.assertTrue(any("presidency.edu.bd" in url for url in web_api.DEFAULT_URLS))
        self.assertTrue(any("/academics/cse" in url for url in web_api.DEFAULT_URLS))


class TestTheFacebookCollector(unittest.TestCase):
    def test_a_page_url_becomes_its_vanity_name(self):
        self.assertEqual(
            facebook_api.page_reference("https://www.facebook.com/presidencyuniversity"),
            "presidencyuniversity",
        )

    def test_a_numeric_id_is_left_alone(self):
        self.assertEqual(facebook_api.page_reference("1234567890"), "1234567890")

    def test_a_graph_url_becomes_the_page(self):
        self.assertEqual(
            facebook_api.page_reference("/v21.0/1234567890/posts"), "1234567890"
        )

    def test_a_missing_token_says_what_is_missing(self):
        with self.assertRaises(facebook_api.FacebookError) as caught:
            facebook_api.fetch_posts("somepage", "")
        self.assertIn("access token", str(caught.exception).lower())

    def test_a_missing_page_says_what_is_missing(self):
        with self.assertRaises(facebook_api.FacebookError):
            facebook_api.fetch_posts("", "a-token")

    def test_a_post_becomes_a_document_with_its_date_and_link(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            post = facebook_api.Post(
                id="12345",
                message="The exam schedule is out.",
                created_time="2026-11-20T10:00:00+0000",
                permalink_url="https://www.facebook.com/x/posts/12345",
                page="presidencyuniversity",
            )
            where = facebook_api.post_document(post, corpus_dir=root / "corpus", root=root)
            written = (root / where).read_text(encoding="utf-8")
            self.assertIn("The exam schedule is out.", written)
            self.assertIn("https://www.facebook.com/x/posts/12345", written)
            meta = json.loads(
                (root / where).with_suffix(".md.meta.json").read_text(encoding="utf-8")
            )
            self.assertEqual(meta["authority"], "official")
            self.assertEqual(meta["source"], "Facebook page")

    def test_the_record_keeps_the_posts_it_has_seen(self):
        post = facebook_api.Post(
            id="1", message="Hello", created_time="2026-11-20", page="p"
        )
        record = facebook_api.record_payload([post], {})
        self.assertEqual(record["count"], 1)
        self.assertEqual(record["posts"]["1"]["message"], "Hello")
        self.assertTrue(record["posts"]["1"]["sha256"])

    def test_a_post_that_is_already_known_keeps_its_record(self):
        post = facebook_api.Post(id="1", message="Hello", created_time="t", page="p")
        previous = facebook_api.record_payload([post], {})
        again = facebook_api.record_payload([post], previous)
        self.assertEqual(again["count"], 1)


class TestTheRefresherKeepsTheRecords(unittest.TestCase):
    """What the collectors read is kept in the student's own profile."""

    class FakeUser:
        def __init__(self, user_id: int = 1) -> None:
            self.id = user_id
            self.email = "student@example.com"

    class FakeStore:
        def __init__(self, connectors: dict | None = None) -> None:
            self.records: dict = {}
            self.connectors = connectors or {}

        def connector_for(self, user, name):
            return self.connectors.get(name)

        def set_record(self, user, key, payload):
            self.records[key] = payload

        def get_record(self, user, key):
            return self.records.get(key)

        def list_users(self):
            return []

        def connector_names(self, user):
            return list(self.connectors)

    def test_the_collected_pages_land_in_the_profile(self):
        from campus_pu.refresh import Refresher

        with TemporaryDirectory() as folder:
            root = Path(folder)
            rebuilds: list[int] = []
            store = self.FakeStore({
                "website": {"account": "", "secret": "", "extra": {"urls": ["https://x.test/a"]}}
            })

            class FakeSettings:
                pass

            FakeSettings.corpus_dir = root / "corpus"
            FakeSettings.root = root

            page = web_api.Page(
                url="https://x.test/a",
                title="A page",
                text="Hello",
                html="<html><body>Hello</body></html>",
                sha256=web_api.content_hash("Hello"),
            )
            with mock.patch.object(web_api, "fetch_page", return_value=page), \
                 mock.patch.object(Refresher, "_reindex", lambda self: rebuilds.append(1)):
                refresher = Refresher(
                    store_factory=lambda: store,
                    resolver_factory=lambda u: None,
                    settings=FakeSettings(),
                )
                report = refresher.refresh_user(self.FakeUser())

            self.assertIn("website", report["refreshed"])
            self.assertTrue(rebuilds, "a changed page must schedule a rebuild")
            self.assertIn("website", store.records, "the record belongs to the profile")
            record = store.records["website"]
            self.assertIn("https://x.test/a", record["pages"])
            self.assertEqual(
                record["pages"]["https://x.test/a"]["sha256"], web_api.content_hash("Hello")
            )
            self.assertTrue(
                (root / "corpus" / "web" / "x-test-a.html").exists(),
                "the document goes into the corpus, where it can be cited",
            )

    def test_a_facebook_failure_is_reported_and_the_others_still_run(self):
        from campus_pu.refresh import Refresher

        store = self.FakeStore({
            "facebook": {"account": "somepage", "secret": "a-token", "extra": {}}
        })

        class FakeSettings:
            corpus_dir = Path("corpus")
            root = Path(".")

        with mock.patch.object(
            facebook_api, "fetch_posts", side_effect=facebook_api.FacebookError("no permission")
        ):
            refresher = Refresher(
                store_factory=lambda: store,
                resolver_factory=lambda u: None,
                settings=FakeSettings(),
            )
            report = refresher.refresh_user(self.FakeUser())

        self.assertIn("facebook", report["errors"])
        self.assertNotIn("facebook", store.records)


class TestTheCollectorsCanBeConnected(unittest.TestCase):
    """The student can watch a page and a Facebook page from the interface."""

    def setUp(self):
        os.environ["CAMPUS_PU_EMBEDDING_BACKEND"] = "hash"
        os.environ["CAMPUS_PU_LLM_PROVIDER"] = "extractive"
        os.environ["CAMPUS_PU_WARMUP"] = "0"
        os.environ["CAMPUS_PU_CONNECTOR_REFRESH_ENABLED"] = "0"

    def tearDown(self):
        for name in (
            "CAMPUS_PU_EMBEDDING_BACKEND",
            "CAMPUS_PU_LLM_PROVIDER",
            "CAMPUS_PU_WARMUP",
            "CAMPUS_PU_CONNECTOR_REFRESH_ENABLED",
        ):
            os.environ.pop(name, None)

    def _client(self, tmp: str):
        from fastapi.testclient import TestClient

        from campus_pu.api.app import create_app

        data = Path(tmp) / "data"
        settings = Settings.from_env(
            accounts_db=data / "accounts.db",
            accounts_key=data / "master.key",
        )
        return TestClient(create_app(settings), base_url="http://localhost")

    def _signed_in(self, client) -> None:
        client.post("/signup", json={
            "name": "A Student", "email": "a@example.com", "password": "password123",
        })
        client.post("/login", json={"email": "a@example.com", "password": "password123"})

    def test_a_student_can_watch_the_websites_pages(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self._client(tmp) as client:
                self._signed_in(client)
                response = client.put(
                    "/me/connectors/website",
                    json={"extra": {"urls": ["https://www.presidency.edu.bd/x"]}},
                )
                self.assertEqual(response.status_code, 200)
                status = client.get("/me/connectors").json()["connectors"]["website"]
                self.assertTrue(status["connected"])
                self.assertEqual(status["urls"], ["https://www.presidency.edu.bd/x"])
                self.assertEqual(status["hint"], "1 page watched")

    def test_a_student_can_watch_a_facebook_page(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self._client(tmp) as client:
                self._signed_in(client)
                response = client.put(
                    "/me/connectors/facebook",
                    json={
                        "account": "https://www.facebook.com/presidencyuniversity",
                        "secret": "a-page-token",
                        "verify": False,
                    },
                )
                self.assertEqual(response.status_code, 200)
                status = client.get("/me/connectors").json()["connectors"]["facebook"]
                self.assertTrue(status["connected"])
                self.assertEqual(status["page"], "presidencyuniversity")
                self.assertNotIn(
                    "a-page-token", str(status), "a token is never sent back to the browser"
                )

    def test_a_facebook_page_without_a_token_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self._client(tmp) as client:
                self._signed_in(client)
                response = client.put(
                    "/me/connectors/facebook",
                    json={"account": "somepage", "verify": False},
                )
                self.assertEqual(response.status_code, 400)
                self.assertIn("token", response.json()["detail"].lower())

    def test_disconnecting_a_collector_removes_its_record(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self._client(tmp) as client:
                self._signed_in(client)
                client.put(
                    "/me/connectors/website",
                    json={"extra": {"urls": ["https://www.presidency.edu.bd/x"]}},
                )
                response = client.delete("/me/connectors/website")
                self.assertEqual(response.status_code, 200)
                status = client.get("/me/connectors").json()["connectors"]["website"]
                self.assertFalse(status["connected"])


if __name__ == "__main__":
    unittest.main()
