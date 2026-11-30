"""The open web, through Agent Reach.

The web search used to be DuckDuckGo's HTML endpoint, and the pages
behind the results were read by stripping their tags.  Both of those
are thin: the endpoint answers with a page of description lines, and a
page that draws itself with JavaScript is read as an empty one.

**Agent Reach** (https://github.com/Panniantong/agent-reach) is a
router for internet access.  Two of its paths are used here:

* **Exa** -- a search that returns the page's own words rather than a
  description of the page.  A search for *Presidency University
  admission fee* comes back with the university's own fee table, which
  is the answer, instead of a list of links to it.
* **the Jina Reader** -- a page fetched as markdown rather than as
  HTML to be stripped.  It reads the text of a page that is drawn by
  JavaScript, and it drops the furniture around it.

Both are **optional**.  A student whose machine has neither still gets
the old behaviour: the DuckDuckGo endpoint and the tag stripper.  A
backend that is not there is a backend that is not used, and a search
that fails is reported as a failure rather than turned into an
empty-but-successful search.

The rule that keeps this honest is unchanged: a web result never enters
the official corpus, and it is labelled as somebody else's words with
its URL.  What has changed is *when* the web is asked about this
university: it is asked when the university's own documents do not
answer the question, so that a gap is filled rather than refused.
"""

from __future__ import annotations

import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
DRAFT = ROOT / "_agent_reach_draft.py"


def patch(name: str, old: str, new: str, marker: str) -> bool:
    path = ROOT / name
    text = path.read_bytes().decode("utf-8")
    crlf = "\r\n" in text
    work = text.replace("\r\n", "\n")
    if marker in work:
        print("  already done:", name, marker)
        return False
    if work.count(old) != 1:
        print("  FAILED:", name, "the anchor was found", work.count(old), "times")
        return False
    work = work.replace(old, new)
    if crlf:
        work = work.replace("\n", "\r\n")
    path.write_bytes(work.encode("utf-8"))
    print("  patched:", name, marker)
    return True


IMPORTS_OLD = """import html
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request"""

IMPORTS_NEW = """import html
import json
import os
import re
import shutil
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request"""

SEARCH_ANCHOR_OLD = """def search(query: str, *, max_results: int = MAX_RESULTS) -> WebSearch:"""

SEARCH_BODY_OLD = """    if not query.strip():
        return WebSearch(query=query, error="nothing to search for")

    data = urllib.parse.urlencode({"q": query}).encode()"""

SEARCH_BODY_NEW = """    if not query.strip():
        return WebSearch(query=query, error="nothing to search for")

    # Agent Reach first, when it is on this machine.  Exa answers with
    # the page's own words, so the model is handed the answer rather
    # than a list of links to it.  The DuckDuckGo endpoint is the
    # fallback, and it is still there for a machine that has neither.
    if agent_reach_available():
        results = search_exa(query, max_results=max_results)
        if results:
            _read_the_pages(results)
            weather = _read_the_weather(query)
            if weather is not None:
                results.insert(0, weather)
            return WebSearch(query=query, results=results)

    data = urllib.parse.urlencode({"q": query}).encode()"""

READ_PAGE_OLD = '''def _read_page(url: str) -> str:
    """The readable text of one page, or ""."""

    try:
        request = urllib.request.Request(
            url,
            headers={
                "User-Agent": _USER_AGENT,
                "Accept": "text/html",
                "Accept-Language": "en-US,en;q=0.9",
            },
        )
        with urllib.request.urlopen(request, timeout=PAGE_TIMEOUT) as response:
            body = response.read().decode("utf-8", errors="replace")
    except (urllib.error.URLError, OSError, TimeoutError, ValueError):
        return ""

    body = re.sub(r"(?is)<(script|style|nav|footer|header|form)[^>]*>.*?</\\1>", " ", body)
    body = re.sub(r"(?s)<[^>]+>", " ", body)
    text = html.unescape(body)
    text = re.sub(r"\\s+", " ", text).strip()
    return text'''

READ_PAGE_NEW = '''def _read_page(url: str) -> str:
    """The readable text of one page, or "".

    The Jina Reader is asked first: it reads a page that draws itself
    with JavaScript, and it gives the text without the furniture around
    it.  The plain fetch is the fallback.
    """

    text = _read_with_jina(url)
    if text:
        return text
    return _read_plain(url)'''


def main() -> int:
    made = 0
    draft = DRAFT.read_text(encoding="utf-8").replace("\r\n", "\n")

    # The block of new code goes in just before the search function.
    block = draft.split('"""\n\nfrom __future__', 1)
    if len(block) != 2:
        print("  FAILED: the draft could not be read")
        return 1
    code = block[1]
    code = code.replace(
        "\n\nfrom __future__ import annotations\n\nimport json\nimport re\nimport shutil\nimport subprocess\nimport urllib.request\nfrom typing import Any\n\nfrom ..textproc import stem, tokenize\n",
        "\n",
    )
    made += patch(
        "campus_pu/integrations/websearch.py",
        SEARCH_ANCHOR_OLD,
        code.strip() + "\n\n\n" + SEARCH_ANCHOR_OLD,
        "agent-reach-block",
    )
    made += patch("campus_pu/integrations/websearch.py", IMPORTS_OLD, IMPORTS_NEW, "agent-reach-imports")
    made += patch("campus_pu/integrations/websearch.py", SEARCH_BODY_OLD, SEARCH_BODY_NEW, "agent-reach-search")
    made += patch("campus_pu/integrations/websearch.py", READ_PAGE_OLD, READ_PAGE_NEW, "agent-reach-reader")
    print("patches made:", made)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
