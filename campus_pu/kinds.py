"""Which kind of schedule a document is: the LAB one, or the FINAL one.

Why this exists
---------------
The university publishes two exam schedules for the same programme, and
they sit in the same corpus with almost the same words in their names:

* ``LAB. FINAL Examination Schedule (Fall 2026) CSE Weekend`` -- the
  laboratory exams, on 27 November;
* ``FINAL Examination Schedule (CSE Weekend) Fall 2026`` -- the written
  (theory) finals, in December.

A student who asks "when is my final exam" or "my theory exam schedule"
wants the second one, and a student who asks for "the lab exam routine"
wants the first.  But both schedules say "FINAL" and both say
"Examination Schedule", so the words of the question match both
documents, and the retriever -- which can only see words -- cannot tell
them apart.  It used to hand the model the LAB rows for a theory
question, and the model answered with the LAB date, the LAB room and the
LAB teacher.  The document was there; it was simply the *other* one.

The distinction is not invented here.  The corpus makes it itself: the
word **LAB** is written into the header of the laboratory schedule, and
it is the only thing that distinguishes the two.  So a document is read
for that word, and a question is read for the word the student used --
"lab" for the laboratory schedule, "theory" or "final" for the written
one.

"theory" and "final" mean the same kind of schedule here
---------------------------------------------------------
In the university parlance the written examination is "theory" and the
laboratory one is "lab"; the two are alternatives of one another, and
the corpus's own word for the written one is FINAL.  So the student's
"theory" and "final" both ask for the FINAL schedule, and "lab" asks for
the other one.  A question that names both ("the difference between the
lab and the theory exam") names no kind at all, and nothing is decided
by it.
"""

from __future__ import annotations

import re

#: The laboratory schedule.
LAB = "lab"

#: The written (theory) final examination schedule.
FINAL = "final"

#: How much of the header is read.  The header is the first lines of the
#: document -- the university puts its title there -- and the rows of a
#: table start right after it.  Reading further would read rows into the
#: title.
HEADER_CHARS = 400

#: "LAB. FINAL Examination Schedule" -- LAB in front of the words
#: "Examination".  A few words are allowed in between so that "LAB
#: FINAL" and "LAB. FINAL" both match.
_LAB_EXAM = re.compile(r"\bLAB\b\.?\s*(?:[A-Za-z]+\s*){0,3}?Examination", re.IGNORECASE)

#: "FINAL Examination Schedule" -- the written examination, with no LAB
#: in front of it.
_FINAL_EXAM = re.compile(r"\bFINAL\b\s*(?:[A-Za-z]+\s*){0,3}?Examination", re.IGNORECASE)

#: The schedule words.  A header that says "FINAL Examination" but no
#: "Schedule" is a sentence about an examination, not the name of a
#: schedule, so it does not declare a kind.
_SCHEDULE = re.compile(r"\b(?:Schedule|Routine)\b", re.IGNORECASE)


def document_kind(text: str) -> str | None:
    """The kind of schedule this document is, read from its own header.

    ``"lab"`` for the laboratory schedule, ``"final"`` for the written
    one, and ``None`` when the document does not declare a kind -- which
    is every document that is not an exam schedule.
    """

    head = (text or "")[:HEADER_CHARS]
    if not head:
        return None
    if _LAB_EXAM.search(head):
        # The laboratory schedule says "LAB. FINAL Examination
        # Schedule", so LAB is checked first: a document that says both
        # is the laboratory one.
        return LAB
    if _FINAL_EXAM.search(head) and _SCHEDULE.search(head):
        return FINAL
    return None


#: The words that put a question in the world of examinations.  A
#: question has to be about an examination before "lab" or "theory" can
#: mean the kind of schedule: "theory of computation" is a course, not
#: a kind of exam.
_EXAM_WORDS = frozenset(
    {"exam", "examination", "schedule", "routine", "test", "midterm"}
)


#: The Bangla words for the two kinds, and for the examinations.
#:
#: A student writes "আমার ফাইনাল পরীক্ষার তারিখ কবে?" and was answered with
#: the **laboratory** exam date, because the kind was read in English
#: only and the word "ফাইনাল" was not a word the code knew.  The
#: question was in Bangla and the answer was about the wrong schedule.
_BANGLA_LAB = ("ল্যাব", "ল্যাবের", "ল্যাবে")
_BANGLA_FINAL = ("ফাইনাল", "ফাইনালের", "ফাইনালে", "থিওরি", "থিওরির", "থিওরী")
_BANGLA_EXAM = ("পরীক্ষা", "পরীক্ষার", "পরীক্ষায়", "রুটিন", "সিডিউল", "শিডিউল")


def question_kind(text: str) -> str | None:
    """The kind of schedule the student is asking about.

    ``"lab"`` when the question says "lab", ``"final"`` when it says
    "theory" or "final", and ``None`` when it says neither or says both.

    The question has to be about an examination for the word to mean a
    kind of schedule.  "theory" alone is a course ("Theory of
    Computation"), and "final" alone is an adjective ("the final fee");
    but "theory final" and "my theory exam schedule" are both about the
    written examination, and "theory" together with "final" is enough on
    its own.

    The question may be in **Bangla**, and the words are read there too:
    "আমার ফাইনাল পরীক্ষার তারিখ কবে?" is a question about the written
    examination, and reading it in English only answered it with the
    laboratory date.
    """

    raw = text or ""
    lowered = raw.lower()

    says_lab = "lab" in lowered or any(word in raw for word in _BANGLA_LAB)
    says_theory = (
        "theory" in lowered
        or "theories" in lowered
        or any(word in raw for word in _BANGLA_FINAL)
    )
    says_final = "final" in lowered or any(word in raw for word in _BANGLA_FINAL)
    about_exams = bool(
        set(re.findall(r"[a-z]+", lowered)) & _EXAM_WORDS
    ) or any(word in raw for word in _BANGLA_EXAM)

    if says_lab and (says_theory or says_final):
        # The question asks for both; it names no kind.
        return None
    if says_lab and about_exams:
        return LAB
    if says_theory and (about_exams or says_final):
        return FINAL
    if says_final and about_exams:
        return FINAL
    return None


def contradicts(document: str | None, question: str | None) -> bool:
    """Does the document declare the *other* kind of schedule?

    A document that does not declare a kind never contradicts: the
    question is not answered by guessing that an unnamed document is the
    wrong one.
    """

    if not document or not question:
        return False
    return document != question


#: The words that carry no subject of their own.  A question made only
#: of these and one kind word is the student naming the kind and nothing
#: else.
_FUNCTION_WORDS = frozenset(
    {
        "i", "want", "wanna", "need", "give", "show", "tell", "send", "me",
        "my", "mine", "please", "just", "only", "for", "of", "the", "a",
        "an", "and", "or", "in", "on", "to", "is", "are", "am", "do", "does",
        "did", "have", "has", "had", "what", "when", "where", "which", "who",
        "how", "why", "get", "got", "it", "that", "this", "there", "can",
        "could", "would", "will", "see", "look", "looking", "find", "help",
        "ok", "okay", "yes", "no", "not", "again", "more", "less", "row",
        "rows", "time", "date", "schedule", "routine", "exam", "examination",
        "test", "midterm", "also", "there", "everything", "all",
    }
)

#: The Bangla words for the two kinds, as words of their own.
_BANGLA_KIND_WORDS = {
    "lab": LAB,
    "labs": LAB,
    "theory": FINAL,
    "final": FINAL,
}


def loose_kind(text: str) -> str | None:
    """The kind a student names with the word and nothing else.

    "theory" on its own is the written schedule.  A student types the
    word and waits for the routine, and the answer that came back was a
    row of somebody else's programme -- because "theory" names no kind
    on its own, the two schedules were both offered, and the laboratory
    one won.  "I want theory" is the same question.

    The word has to be **all** the question says.  "theory of
    computation" is a course, and "the final fee" is a fee: both say
    something else as well, and a question that says something else
    names no kind.
    """

    raw = text or ""
    lowered = raw.lower()
    words = set(re.findall(r"[a-z]+", lowered))
    content = words - _FUNCTION_WORDS

    says_lab = "lab" in content
    says_theory = "theory" in content
    says_final = "final" in content

    # The Bangla words count the same way, and they are not in the
    # English word list at all.
    bangla_lab = any(word in raw for word in _BANGLA_LAB)
    bangla_final = any(word in raw for word in _BANGLA_FINAL)
    if not content and not (bangla_lab or bangla_final):
        return None
    if content and not content <= {"theory", "lab", "final", "labs"}:
        # Something else was said, so the word is part of it.
        return None
    if content and (bangla_lab or bangla_final):
        # English and Bangla kind words together name no kind.
        return None
    says_lab = says_lab or bangla_lab
    says_theory = says_theory or bangla_final
    says_final = says_final or bangla_final

    if says_lab and (says_theory or says_final):
        return None
    if says_lab:
        return LAB
    if says_theory or says_final:
        return FINAL
    return None
