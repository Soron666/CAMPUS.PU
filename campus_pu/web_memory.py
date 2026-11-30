"""What PUPA scraped, and what she remembers of it.

Why this exists
---------------

The web is a tool for filling a **gap** in the university's own documents,
and the answer that comes back from a page the university does not publish
is worth keeping.  The student asked once.  The next time the same question
comes -- in another session, a week later -- the answer should not have to
be looked up again, and the address should be the **same** one, because a
page that has moved is a page the student cannot follow.

So a note is kept of every page the open web gave: the question that was
asked, the title of the page, its address, and a piece of the page's own
words.

What is kept is small: the question that was asked, the title of the page,
its address, a piece of the page's own words, and the answer that was
given at the time -- **with the date it was given**.

The answer is kept for the one question it answers: "what did you tell me
about the scholarship?" is answered from what was said then, and the date
is said with it.  It is never handed out as today's answer: a page's price
list, a notice's date and a course's requirement are all true on the day
they are read, and the **page** is read again when a question needs it.

A note is **external** everywhere it is shown, because a page from the open
web is somebody else's words and not the university's own statement.  The
label follows the note into the answer, so a citation can still say whose
words these are.

The notes belong to the account that looked them up.  They are **not**
corpus documents: the corpus is the university's own words, and a page from
the open web would be a lie if it were filed among them.
"""

from __future__ import annotations

import datetime
from typing import Any

from .textproc import content_tokens

#: How many notes an account keeps.  A student asks a few dozen questions
#: that the university's own documents do not answer, and this is enough
#: for the ones that matter without the memory becoming a second corpus.
NOTE_LIMIT = 60

#: How much of the page's own words a note keeps.  A passage the model can
#: read needs the words around the answer, not the whole page.
SNIPPET_CHARS = 600

#: The words that are never part of a question's meaning, so they cannot
#: match one note to another question.
_IGNORED = {"what", "which", "who", "whom", "whose", "when", "where", "why",
            "how", "much", "many", "long", "old", "the", "and", "for", "does",
            "do", "did", "is", "are", "was", "were", "about"}


def make(
    question: str,
    *,
    title: str = "",
    url: str = "",
    source: str = "",
    snippet: str = "",
    answer: str = "",
) -> dict[str, Any]:
    """One note of a page the open web gave.

    The note keeps the question it answers, so that the same question can
    find it again, and the address of the page, so that the student can go
    and look at it themselves.
    """

    text = (snippet or "").strip()
    if len(text) > SNIPPET_CHARS:
        text = text[:SNIPPET_CHARS].rsplit(" ", 1)[0] + " ..."
    return {
        "question": (question or "").strip(),
        "title": (title or "").strip(),
        "url": (url or "").strip(),
        "source": (source or "").strip(),
        "snippet": text,
        "answer": (answer or "").strip(),
        "at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
    }


def remember(notes: list[dict[str, Any]] | None, note: dict[str, Any]) -> list[dict[str, Any]]:
    """The notes with this one in them.

    A page that is **already noted** keeps its note, and keeps the date it
    was read: a page that was remembered is not a page that was read again,
    and a note that changed its date every time the question was asked
    would be saying it was read today when it was not.

    A page that is new goes in at the front, and the oldest is let go when
    there are too many.
    """

    kept: list[dict[str, Any]] = []
    known = False
    for old in notes or []:
        if not isinstance(old, dict):
            continue
        if old.get("url") and old.get("url") == note.get("url"):
            known = True
        kept.append(old)
    if not known:
        kept.insert(0, note)
    return kept[:NOTE_LIMIT]


def recalls(notes: list[dict[str, Any]] | None, question: str) -> list[dict[str, Any]]:
    """The notes that are about the same thing as this question.

    The match is on the **question's own words**, stemmed and without the
    stop words: a note about "the credit fee for CSE322" is found again by
    "what is the credit fee for CSE322?" and by "how much is a credit in
    CSE322 worth?".

    A note with no question of its own is never recalled: nothing says what
    it is about, and a note that matches everything is a note that answers
    nothing.
    """

    wanted = {t for t in content_tokens(question or "") if t not in _IGNORED}
    if not wanted:
        return []
    found: list[dict[str, Any]] = []
    for note in notes or []:
        if not isinstance(note, dict):
            continue
        own = {t for t in content_tokens(str(note.get("question") or "")) if t not in _IGNORED}
        if not own:
            continue
        shared = own & wanted
        if not shared:
            continue
        #: One word in common is a coincidence; two is a subject; three
        #: is the same question asked again.
        if len(shared) < 2 and not own <= wanted:
            continue
        found.append(note)
    return found


def as_result(note: dict[str, Any]) -> Any:
    """The note as a web result, so that it is labelled like one.

    A remembered page is labelled **E** beside the corpus's own passages,
    with its address, exactly as a page that has just been fetched is.  The
    model must not be able to tell the difference -- and it must not be
    able to tell the difference in the *wrong* direction either: a page
    that was read last week is still somebody else's words.
    """

    from .integrations.websearch import WebResult

    return WebResult(
        title=str(note.get("title") or ""),
        url=str(note.get("url") or ""),
        snippet=str(note.get("snippet") or ""),
        source=str(note.get("source") or ""),
        read=True,
    )


def passage(notes: list[dict[str, Any]] | None) -> str:
    """The notes as one piece of text, for the student to read."""

    parts: list[str] = []
    for note in notes or []:
        if not isinstance(note, dict):
            continue
        question = str(note.get("question") or "").strip()
        title = str(note.get("title") or "").strip()
        url = str(note.get("url") or "").strip()
        snippet = str(note.get("snippet") or "").strip()
        if not (title or url):
            continue
        block = []
        if question:
            block.append(f"Asked: {question}")
        if title:
            block.append(f"Page: {title}")
        if url:
            block.append(f"URL: {url}")
        if snippet:
            block.append(snippet)
        parts.append("\n".join(block))
    if not parts:
        return ""
    return "What I looked up on the web before\n\n" + "\n\n".join(parts)
