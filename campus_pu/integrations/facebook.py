"""The university's Facebook page, collected.

The capstone paper collects the student and alumni groups on Facebook as
one of its sources (arXiv:2511.04172, section III-A).  This module does
the same thing for one page, through the Graph API, which is the only
supported way to read a page's posts.

What the student needs to give is a page and a token:

* the **page** -- a numeric id, a vanity name, or the page's own URL;
* a **token** -- a page access token with the ``pages_read_engagement``
  permission, taken from the Meta developer console.

The token is stored encrypted in the student's own profile and is never
sent back to the browser.  Without one, the collector says so plainly
instead of failing with a bare error code -- Facebook's own message is
kept, because it says which permission is missing.

Each post becomes a document in the corpus (the post's text, its date and
its link), so a question like "what did the department announce about the
exam?" can be answered from the page and cited back to the post.  The
record of what was collected -- every post's id, its date and its hash --
is kept in the student's profile.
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

from ..util import now_iso, relative_to, slugify

#: The Graph API version this collector speaks.
GRAPH_VERSION = "v21.0"

#: The directory of the corpus where collected posts are written.
SOCIAL_DIRNAME = "social"

#: How many posts are asked for in one call.  A page posts a few times a
#: week, so a hundred covers the last few months and the collector
#: stops at the posts it has not seen before.
DEFAULT_LIMIT = 50

_USER_AGENT = "CAMPUS.PU/1.0"


@dataclass
class Post:
    """One post on the page."""

    id: str
    message: str = ""
    created_time: str = ""
    permalink_url: str = ""
    page: str = ""
    fetched_at: str = field(default_factory=now_iso)
    document: str = ""
    error: str = ""

    @property
    def ok(self) -> bool:
        return not self.error and bool(self.message.strip())

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "message": self.message,
            "created_time": self.created_time,
            "permalink_url": self.permalink_url,
            "page": self.page,
            "fetched_at": self.fetched_at,
            "error": self.error,
        }


class FacebookError(Exception):
    """Facebook refused, and said why."""


def page_reference(page: str) -> str:
    """The Graph reference of a page.

    A page can be named in three ways -- a numeric id, a vanity name
    ("pu.edu.bd"), or the URL of the page -- and the Graph API accepts
    the first two.  A URL is reduced to its last path segment, which is
    the vanity name, because the page's own name is what the URL ends
    with.
    """

    value = (page or "").strip()
    if not value:
        return ""
    if "facebook.com" in value:
        parsed = urllib.parse.urlparse(value)
        value = parsed.path.strip("/").split("/")[0]
    # A Graph URL of the form /v21.0/123456/posts is already a reference.
    match = re.match(r"^/?v?\d+\.\d+/([0-9A-Za-z._-]+)", value)
    if match:
        return match.group(1)
    return value


def fetch_posts(
    page: str,
    token: str,
    *,
    limit: int = DEFAULT_LIMIT,
    timeout: int = 30,
) -> list[Post]:
    """Read the posts of a page.

    Facebook's own error is kept and passed on: "no permission" and
    "no such page" need different answers, and the student is the one
    who can act on both.
    """

    reference = page_reference(page)
    if not reference:
        raise FacebookError("no Facebook page was named")
    if not token:
        raise FacebookError(
            "no Facebook access token -- a page access token with the "
            "pages_read_engagement permission is needed to read a page"
        )

    query = urllib.parse.urlencode({
        "access_token": token,
        "fields": "id,message,created_time,permalink_url",
        "limit": limit,
    })
    url = (
        f"https://graph.facebook.com/{GRAPH_VERSION}/{reference}/feed?{query}"
    )
    request = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8", errors="replace"))
    except urllib.error.HTTPError as error:
        detail = ""
        try:
            body = json.loads(error.read().decode("utf-8", errors="replace"))
            detail = (body.get("error") or {}).get("message", "")
        except Exception:  # noqa: BLE001 - the status alone is still useful
            detail = ""
        raise FacebookError(detail or f"HTTP {error.code}") from error
    except json.JSONDecodeError as error:
        raise FacebookError(f"Facebook sent something that was not JSON: {error}") from error
    except Exception as error:  # noqa: BLE001
        raise FacebookError(f"{type(error).__name__}: {error}") from error

    if "error" in payload:
        message = (payload.get("error") or {}).get("message", "Facebook refused the request")
        raise FacebookError(message)

    posts: list[Post] = []
    for item in payload.get("data") or []:
        posts.append(Post(
            id=str(item.get("id") or ""),
            message=(item.get("message") or "").strip(),
            created_time=item.get("created_time") or "",
            permalink_url=item.get("permalink_url") or "",
            page=reference,
        ))
    return posts


def post_document(post: Post, *, corpus_dir: Path, root: Path) -> str:
    """Write one post into the corpus as a document.

    The post's text is the document, with its date and its link at the
    front so that a citation can say when it was posted and where to go.
    """

    slug = slugify(f"{post.page}-{post.id}") or f"post-{post.id}"
    directory = Path(corpus_dir) / SOCIAL_DIRNAME
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{slug}.md"

    lines = [f"# {post.page} — {post.created_time or 'post'}".strip()]
    if post.permalink_url:
        lines.append(post.permalink_url)
    lines.append("")
    lines.append(post.message)
    path.write_text("\n".join(lines).strip() + "\n", encoding="utf-8")

    meta = {
        "title": f"{post.page} post — {post.created_time or post.id}",
        "url": post.permalink_url or f"https://www.facebook.com/{post.page}",
        "authority": "official",
        "publisher": "Presidency University",
        "source": "Facebook page",
        "retrieved_at": post.fetched_at,
        "published": post.created_time or None,
        "notes": f"post {post.id} on {post.page}",
    }
    (directory / f"{slug}.md.meta.json").write_text(
        json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return relative_to(path, root)


def post_hash(post: Post) -> str:
    """The hash of a post's text.

    The same SHA-256 the website collector uses, so that "has this
    changed?" is one question with one answer across the collectors.
    """

    normalised = re.sub(r"\s+", " ", post.message or "").strip()
    return hashlib.sha256(normalised.encode("utf-8")).hexdigest()


def record_payload(
    posts: list[Post],
    previous: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """The record of what the page has given us so far.

    The posts already seen are kept, with their hashes, so a later
    collection only writes what is new.  The record is the student's
    own: it says what their page said and when.
    """

    previous = previous or {}
    known = dict(previous.get("posts") or {})
    entries: dict[str, Any] = dict(known)

    for post in posts:
        if not post.ok:
            continue
        entries[post.id] = {
            "id": post.id,
            "message": post.message[:20000],
            "created_time": post.created_time,
            "permalink_url": post.permalink_url,
            "page": post.page,
            "sha256": post_hash(post),
            "fetched_at": post.fetched_at,
            "document": post.document,
        }

    return {
        "fetched_at": now_iso(),
        "page": (posts[0].page if posts else previous.get("page", "")),
        "posts": entries,
        "count": len(entries),
    }
