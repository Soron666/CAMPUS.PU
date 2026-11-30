"""Which name a document should be called by.

The same file can reach the corpus twice, under two names.  A student
uploads the CSE exam routine as "LAB Exam routine CSE", and a moment
later uploads the very same file as "CSE Weekend FINAL Schedule - Fall
2026 (theory)" -- and the second name is the correct one, because the
file's own header says "FINAL Examination Schedule (CSE Weekend) Fall
2026".  The first upload is the *laboratory* schedule, and it is a
different file.

De-duplication keeps the first name it meets, so the written (theory)
schedule was called "LAB Exam routine CSE" and answered questions about
the theory examination with the laboratory date, the laboratory room
and the laboratory teacher.  Every name was kept -- the other name is
still searchable and is still shown as "also filed as" -- but the name
the document is *called* has to be the one the document agrees with.

How the names are compared
--------------------------
By the words they share with the document's own header.  The header is
the title the university wrote at the top of the page, and a name that
agrees with it is the name the student will recognise:

* "CSE Weekend FINAL Schedule - Fall 2026 (theory)" agrees with
  "FINAL Examination Schedule (CSE Weekend) Fall 2026" on six of its
  seven words;
* "LAB Exam routine CSE" agrees with it on one.

A word counts as shared when the header contains it, or when the header
contains a word that starts with it -- "Exam" is the beginning of
"Examination", and the two are the same word to a student.
"""

from __future__ import annotations

from ..textproc import content_tokens


def _covers(name_token: str, header_tokens: set[str]) -> bool:
    """Is this word of a name present in the document's header?"""

    if name_token in header_tokens:
        return True
    if len(name_token) >= 4:
        # "exam" is the beginning of "examination", and a student who
        # wrote "Exam" in the file name meant the same word.
        return any(other.startswith(name_token) for other in header_tokens)
    return False


def name_score(name: str, header: str) -> float:
    """How much of a name the document's own header agrees with.

    The score is the share of the **name's** words that the header has.
    A name made of words the header does not have is a name the
    document does not answer to, however long it is.
    """

    tokens = [token for token in content_tokens(name or "") if len(token) >= 3]
    if not tokens:
        return 0.0
    header_tokens = set(content_tokens(header or ""))
    if not header_tokens:
        return 0.0
    shared = sum(1 for token in tokens if _covers(token, header_tokens))
    return shared / len(tokens)


def best_name(names: list[str], header: str) -> str:
    """The name the document's own header agrees with most.

    The first name wins a tie: the order the names arrived in is the
    order the student gave them, and a tie means the header says nothing
    about which of them is meant.
    """

    best = ""
    best_score = -1.0
    for name in names:
        if not (name or "").strip():
            continue
        score = name_score(name, header)
        if score > best_score:
            best = name.strip()
            best_score = score
    return best


def header_text(text: str, limit: int = 400) -> str:
    """The top of a document: where the university writes its title."""

    return (text or "")[:limit]
