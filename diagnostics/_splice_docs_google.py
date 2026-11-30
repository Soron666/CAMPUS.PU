"""What this session changed, written down.

Three things, and all three are in the code:

* **A connected Google answers.** The Classroom and the Calendar are
  read in a browser, with the session's own cookies, once the page has
  drawn itself -- because Google's web apps draw themselves with
  JavaScript and a download of the HTML is a shell with no student's
  data in it.
* **A failure that is reported must not raise.** The line that was
  meant to say *why* a read failed raised an ``AttributeError``
  instead, and the student was shown the crash rather than the reason.
* **The web fills a gap.** Agent Reach (Exa and the Jina Reader) is
  used when it is on the machine, and a question about this university
  is searched when the university's own documents did not answer it --
  so a gap is filled rather than refused.
"""

from __future__ import annotations

import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent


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


# ── README.md ────────────────────────────────────────────────────────────

README_GOOGLE_OLD = """is the session that comes back — **never the password**. The classroom
and the calendar are then read out of your own pages with that session.
"""

README_GOOGLE_NEW = """is the session that comes back — **never the password**. The classroom
and the calendar are then read out of your own pages with that session.

**A password session is read in a browser.** Google's own web apps draw
themselves with JavaScript: the Classroom home page is a shell that
fills itself in once the page has loaded, and the calendar is a grid
that is drawn afterwards. A program that downloads the HTML gets the
shell — and a reader that reads only the shell finds no coursework in
it, and has to tell a student who connected Google an hour ago that
"Google Classroom is not connected". So the session is read the way the
student reads it: in a browser, with the session's own cookies, once
the page has drawn itself. The courses come from the cards on the
Classroom home page, the coursework from the Classwork tab, and the
events from the calendar's own weeks — walked forward, because the week
that opens is often empty.
"""

README_WEB_OLD = """For those, the assistant searches the open web — but the decision is
made **in code**, not by the model. A question that names this
university, or your own record, is never searched: the university is
the authority on itself and no web page is the authority on you.

A question about *this* university's own business is not searched either
— its admissions rules, its fees, its courses. That rule is written
down because its absence was expensive: the search answered "the
admission requirements for CSE" with Harvard's and Yale's, and "the
fees for msc" with the price of an MSC **cruise**. Handed two
universities' answers and this university's own, the model declined —
because they did not agree. Another university's rules are not this
university's rules, so "the fees of other private universities in
Bangladesh" *is* a question for the web.
"""

README_WEB_NEW = """For those, the assistant searches the open web — but the decision is
made **in code**, not by the model. A question about your own record is
never searched: no web page is the authority on you.

A question about *this* university's own business — its admissions
rules, its fees, its courses — is searched **only when the university's
own documents did not answer it**. That rule is written down because
its absence was expensive: the search answered "the admission
requirements for CSE" with Harvard's and Yale's, and "the fees for msc"
with the price of an MSC **cruise**. Handed two universities' answers
and this university's own, the model declined — because they did not
agree.

So the order does not change: the university's own documents are still
what you are given when they hold the answer, and the corpus passages
are still dropped when they do not. What has changed is that a question
the corpus cannot answer is **no longer refused** when the web holds
one — the answer is given, it is labelled as somebody else's words, and
it carries the URL it came from. Another university's rules are not this
university's rules, so "the fees of other private universities in
Bangladesh" *is* a question for the web.
"""

README_REACH_OLD = """Two things had to be true before the web could answer anything. The"""

README_REACH_NEW = """**The web is reached through Agent Reach**
([github.com/Panniantong/agent-reach](https://github.com/Panniantong/agent-reach)),
a router for internet access, when it is on the machine. Two of its
paths are used: **Exa**, a search that answers with the page's own
words rather than a description of the page — a search for the CSE
tuition fee comes back with the university's own fee table, which is
the answer, instead of a list of links to it — and the **Jina Reader**,
which fetches a page as markdown rather than as HTML to be stripped, so
that a page which draws itself with JavaScript can be read at all.

Both are optional. A machine without them still gets the old behaviour:
the DuckDuckGo endpoint and the tag stripper. A backend that is not
there is a backend that is not used, and a search that fails is
reported as a failure rather than turned into an empty-but-successful
search.

Two things had to be true before the web could answer anything. The"""

# ── QUICKSTART.md ────────────────────────────────────────────────────────

QUICK_OLD = """**What is kept can be taken away.**"""

QUICK_NEW = """**Google is read in a browser.** Google's Classroom and Calendar draw
themselves with JavaScript, so the assistant reads them the way you
read them: in Chrome, with your own session, once the page has drawn
itself. That is why your coursework, your due dates and your calendar
appear without any Cloud project or OAuth key.

**What is kept can be taken away.**"""

# ── AGENTS.md ────────────────────────────────────────────────────────────

AGENTS_OLD = """* **The files that arrive on a phone are memory.** A file that arrives --
  through the linked phone or through Meta's webhook -- is read with the
  corpus's own readers, so a picture is read by OCR, and is saved into
  the corpus as the student's own material under the file's own name. It
  is then answerable from and citable by name. The same file is not read
  twice; a file whose size changed is read again, because a changed size
  is a changed file. A file that cannot be read keeps its reason and is
  tried again later -- it is not forgotten.
"""

AGENTS_NEW = """* **The files that arrive on a phone are memory.** A file that arrives --
  through the linked phone or through Meta's webhook -- is read with the
  corpus's own readers, so a picture is read by OCR, and is saved into
  the corpus as the student's own material under the file's own name. It
  is then answerable from and citable by name. The same file is not read
  twice; a file whose size changed is read again, because a changed size
  is a changed file. A file that cannot be read keeps its reason and is
  tried again later -- it is not forgotten.
* **A password session is read in a browser.** Google's web apps draw
  themselves with JavaScript, so a download of the HTML is a shell with
  none of the student's data in it. The Classroom and the Calendar are
  read in Chrome, with the session's own cookies, once the page has
  drawn itself. A student who connected Google an hour ago must never
  be told that Google is not connected.
* **"Not connected" and "connected but could not be read" are different
  problems.** Only one of them is fixed by connecting the service, so
  the answer says which one it is and carries the reason. A failure that
  is *reported* must not raise on its way out: the line that was meant
  to say why a read failed raised an `AttributeError` instead, and the
  student was shown the crash rather than the reason.
* **The web fills a gap; the corpus still comes first.** A question
  about this university is searched when the university's own documents
  did not answer it, and the answer is labelled external with its URL.
  A question about the student is never searched. The web is reached
  through Agent Reach when it is on the machine -- Exa for the search
  and the Jina Reader for the pages -- and the old endpoints are the
  fallback when it is not.
"""


def main() -> int:
    made = 0
    made += patch("README.md", README_GOOGLE_OLD, README_GOOGLE_NEW, "readme-google-browser")
    made += patch("README.md", README_WEB_OLD, README_WEB_NEW, "readme-web-gap")
    made += patch("README.md", README_REACH_OLD, README_REACH_NEW, "readme-agent-reach")
    made += patch("QUICKSTART.md", QUICK_OLD, QUICK_NEW, "quick-google-browser")
    made += patch("AGENTS.md", AGENTS_OLD, AGENTS_NEW, "agents-session-rules")
    print("patches made:", made)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
