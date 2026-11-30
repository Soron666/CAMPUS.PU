"""Let the web fill a gap in the university's own documents.

Until now a question about this university was never searched: the
university is the authority on itself, and a search for its admission
rules comes back with Harvard's.  That is right while the corpus
answers, and it is a refusal while it does not.

So the web is now asked about this university **when the corpus did not
answer**.  The order does not change: the university's own documents
are still what the student is given when they hold the answer, and the
corpus passages are still dropped when they do not.  What is new is
that a question the corpus cannot answer is no longer refused when the
web holds one -- the answer is given, it is labelled as somebody
else's words, and it carries the URL it came from.

A question about **the student** is still never searched: no web page
holds one student's CGPA.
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


SIGNATURE_OLD = """def question_is_external(
    question: str, *, personal: bool = False, reading: str = ""
) -> bool:"""

SIGNATURE_NEW = """def question_is_external(
    question: str, *, personal: bool = False, reading: str = "", gap: bool = False
) -> bool:"""

UNIVERSITY_OLD = """    # The university named outright.
    if any(marker in text for marker in _UNIVERSITY_MARKERS):
        return False"""

UNIVERSITY_NEW = """    # The university named outright.  When the university's own
    # documents did not answer, the web is asked anyway: a question the
    # corpus cannot answer is a gap, and the answer says which source
    # it came from.
    if any(marker in text for marker in _UNIVERSITY_MARKERS):
        return gap"""

SUBJECT_OLD = """    # The university's own business: its rules, its fees, its courses.
    # This is the question that was being answered with another
    # university's pages.
    if _mentions_university_subject(text):
        return False"""

SUBJECT_NEW = """    # The university's own business: its rules, its fees, its courses.
    # This is the question that was being answered with another
    # university's pages -- so it is not searched while the corpus
    # holds the answer, and it is searched when the corpus does not.
    if _mentions_university_subject(text):
        return gap"""

DOC_OLD = """    So the web is asked only when neither of the first two applies."""

DOC_NEW = """    So the web is asked only when neither of the first two applies --
    with one exception, the ``gap`` argument.  A question about this
    university is searched when the university's own documents did not
    answer it.  The corpus still comes first, and a web result is
    still somebody else's words with its URL; what has changed is that
    a gap is filled rather than refused.

    So the web is asked only when neither of the first two applies,
    or when the corpus was silent and ``gap`` is true."""

ANSWERER_OLD = """                and websearch.question_is_external(
                    question, personal=personal_question, reading=web_question
                )
            ):"""

ANSWERER_NEW = """                and websearch.question_is_external(
                    question,
                    personal=personal_question,
                    reading=web_question,
                    gap=gap,
                )
            ):"""

ANSWERER_GAP_OLD = """            web_question = search_query or question
            if ("""

ANSWERER_GAP_NEW = """            web_question = search_query or question
            # A question about this university is searched too, but only
            # when the university's own documents did not answer it.
            # The corpus comes first and the corpus passages are still
            # what the student is given when they hold the answer; what
            # is new is that a question the corpus cannot answer is
            # not refused when the web holds one.
            gap = not search.sufficient and not personal_sufficient
            if ("""


def main() -> int:
    made = 0
    made += patch("campus_pu/integrations/websearch.py", SIGNATURE_OLD, SIGNATURE_NEW, "gap-signature")
    made += patch("campus_pu/integrations/websearch.py", UNIVERSITY_OLD, UNIVERSITY_NEW, "gap-university")
    made += patch("campus_pu/integrations/websearch.py", SUBJECT_OLD, SUBJECT_NEW, "gap-subject")
    made += patch("campus_pu/integrations/websearch.py", DOC_OLD, DOC_NEW, "gap-doc")
    made += patch("campus_pu/grounding/answerer.py", ANSWERER_GAP_OLD, ANSWERER_GAP_NEW, "gap-variable")
    made += patch("campus_pu/grounding/answerer.py", ANSWERER_OLD, ANSWERER_NEW, "gap-call")
    print("patches made:", made)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
