"""The university's own website, collected and versioned.

This is the crawler the capstone paper describes (arXiv:2511.04172, section
III-A): the university's pages are fetched, the extracted text is hashed with
SHA-256, and the hash decides whether anything has actually changed.  A
page whose text hashes to the same value as last time is not collected
again -- no second copy of the same document enters the corpus, and no
version is written -- and a page whose text has changed gets a new version
while the old one stays in the record.

Two things are written, and they go to two different places on purpose:

* the **document** goes into the corpus (``corpus/web/<slug>.html`` with its
  sidecar), where the ordinary builder chunks it, embeds it and makes it
  citable -- the last step of the paper's ingestion pipeline;
* the **record** goes into the student's own profile (``accounts.db``), and
  it holds the hash, the timestamps and the earlier versions of the text.
  The corpus holds what the assistant may quote; the profile holds what
  this student collected.

Nothing here is invented.  A page that cannot be fetched is reported as an
error against that page, and the other pages are collected anyway.
"""

from __future__ import annotations

import hashlib
import json
import re
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..corpus.loaders import html_to_text
from ..util import now_iso, relative_to, slugify

#: The directory of the corpus where collected pages are written.  It is
#: the same directory the pages already in the corpus live in, so the
#: builder treats a collected page exactly like a downloaded one.
WEB_DIRNAME = "web"

#: How many earlier versions of a page's text are kept in the record.
#: The paper keeps every version; a profile that grew without limit would
#: eventually be the largest thing in the database, so the old ones are
#: trimmed and the count of what was trimmed is reported.
VERSION_HISTORY = 5

#: The pages collected when the student names none.  They are the
#: university's front page, the department's own page, and the notices
#: page -- the one that changes most often and that every student of the
#: department needs.
DEFAULT_URLS = (
    "https://www.presidency.edu.bd/",
    "https://www.presidency.edu.bd/academics/cse",
    "https://www.presidency.edu.bd/academics/cse/notices",
)

_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36 CAMPUS.PU/1.0"
)


@dataclass
class Page:
    """One page as it was collected."""

    url: str
    title: str = ""
    text: str = ""
    html: str = ""
    sha256: str = ""
    fetched_at: str = field(default_factory=now_iso)
    status: int = 0
    error: str = ""
    document: str = ""

    @property
    def ok(self) -> bool:
        return not self.error and bool(self.text.strip())

    def to_dict(self) -> dict[str, Any]:
        return {
            "url": self.url,
            "title": self.title,
            "sha256": self.sha256,
            "fetched_at": self.fetched_at,
            "status": self.status,
            "error": self.error,
            "document": self.document,
        }


def content_hash(text: str) -> str:
    """The SHA-256 of a page's text.

    The whitespace is normalised first, exactly as the corpus builder
    normalises it before it hashes a document, so the two hashes mean the
    same thing: a page that only changed its line wrapping has not
    changed.
    """

    normalised = re.sub(r"\s+", " ", text or "").strip()
    return hashlib.sha256(normalised.encode("utf-8")).hexdigest()


def page_slug(url: str) -> str:
    """The name a page is filed under."""

    parsed = urllib.parse.urlparse(url)
    name = (parsed.netloc + parsed.path).replace("www.", "")
    return slugify(name) or "page"


def fetch_page(url: str, *, timeout: int = 30) -> Page:
    """Fetch one page and read its text.

    A page that cannot be fetched is a page with an error on it, not an
    exception: one dead link must not stop the rest of the collection.
    """

    page = Page(url=url)
    request = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read()
            charset = response.headers.get_content_charset() or "utf-8"
            page.status = getattr(response, "status", 200) or 200
    except urllib.error.HTTPError as error:
        page.status = error.code
        page.error = f"HTTP {error.code}"
        return page
    except Exception as error:  # noqa: BLE001 - reported against the page
        page.error = f"{type(error).__name__}: {error}"
        return page

    body = raw.decode(charset, errors="replace")
    page.html = body
    page.text, page.title = html_to_text(body)
    if not page.text.strip():
        page.error = "the page had no readable text"
        return page
    page.sha256 = content_hash(page.text)
    return page


def save_page(page: Page, corpus_dir: Path, *, root: Path) -> str:
    """Write the page into the corpus and return where it went.

    The raw HTML is written, not the extracted text, so the corpus's own
    reader and its site-furniture filter treat a collected page exactly
    like a page that was downloaded by hand.  The sidecar carries the
    provenance: where it came from, when it was retrieved, and which
    student collected it.
    """

    slug = page_slug(page.url)
    directory = Path(corpus_dir) / WEB_DIRNAME
    directory.mkdir(parents=True, exist_ok=True)
    html_path = directory / f"{slug}.html"
    meta_path = directory / f"{slug}.html.meta.json"

    html_path.write_text(page.html or page.text, encoding="utf-8")
    meta = {
        "title": page.title or page.url,
        "url": page.url,
        "authority": "official",
        "publisher": "Presidency University",
        "source": "collected website",
        "retrieved_at": page.fetched_at,
        "notes": f"collected from {page.url}",
    }
    meta_path.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    return relative_to(html_path, root)


def collect(
    urls: list[str],
    *,
    corpus_dir: Path,
    root: Path,
    previous: dict[str, Any] | None = None,
    timeout: int = 30,
) -> tuple[list[Page], list[str]]:
    """Collect a set of pages, and say which of them changed.

    ``previous`` is the record from the last collection: its ``pages``
    mapping holds the hash each URL had.  A page whose hash is unchanged
    is not written again -- that is the point of the hash -- and a page
    whose hash is new gets a new version, with the earlier text kept in
    the record.

    Returns the pages that were fetched and the URLs that changed.
    """

    known = dict((previous or {}).get("pages") or {})
    pages: list[Page] = []
    changed: list[str] = []
    for url in urls:
        page = fetch_page(url, timeout=timeout)
        if not page.ok:
            pages.append(page)
            continue
        before = known.get(url) or {}
        if before.get("sha256") == page.sha256:
            # The same content: no new document, no new version.  The
            # page is still recorded, because "we looked and it had not
            # changed" is worth knowing.
            page.document = before.get("document", "")
            pages.append(page)
            continue
        pages.append(page)
        changed.append(url)
    return pages, changed


def record_payload(
    pages: list[Page],
    previous: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """The record of one collection: the pages, their hashes and their versions.

    The earlier versions of a page's text are kept here rather than in
    the corpus, because the corpus holds what may be quoted and the
    profile holds what this student collected -- including the history
    the paper keeps.
    """

    previous = previous or {}
    known = dict(previous.get("pages") or {})
    versions = dict(previous.get("versions") or {})

    entries: dict[str, Any] = {}
    for page in pages:
        if not page.ok:
            # Keep what was known about a page that failed, so a later
            # successful fetch is compared against the last good version
            # rather than against nothing.
            before = known.get(page.url)
            if before:
                entries[page.url] = before
            continue
        history = list(versions.get(page.url) or [])
        before = known.get(page.url) or {}
        if before.get("sha256") and before.get("sha256") != page.sha256:
            # The content changed: the old text becomes a version.
            history.append({
                "sha256": before.get("sha256"),
                "fetched_at": before.get("fetched_at"),
                "title": before.get("title"),
                "text": (before.get("text") or "")[:40000],
            })
        trimmed = max(0, len(history) - VERSION_HISTORY)
        versions[page.url] = history[-VERSION_HISTORY:] if history else []
        entries[page.url] = {
            "url": page.url,
            "title": page.title,
            "sha256": page.sha256,
            "fetched_at": page.fetched_at,
            "status": page.status,
            "error": page.error,
            "document": page.document,
            "text": page.text[:40000],
        }

    return {
        "fetched_at": now_iso(),
        "pages": entries,
        "versions": {url: value for url, value in versions.items() if value},
        "trimmed_versions": sum(
            max(0, len((previous.get("versions") or {}).get(url) or []) - VERSION_HISTORY)
            for url in entries
        ),
    }
