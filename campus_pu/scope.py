"""Is this question about the university, about the student, or about neither?

Why this exists
---------------
The assistant has three doors:

* the **corpus** -- the university's own documents, and the open web for
  questions about the world;
* the **record** -- the signed-in student's own SIMS record, their
  coursework, their messages;
* and, for everything else, an honest answer that says what this
  assistant is for.

The third door had no name, and questions fell into the wrong one.  "Write
me a poem about the rain" contains the word "me", and the word made the
question a question about the student's record: the answer came back
*"I could not find that in your own record"*, which is a true sentence
about a poem.

So the question is put in the open here, and the three doors are told
apart by **what the question is about**:

* a question about the university -- its rules, its fees, its courses,
  its notices;
* a question about the student -- their results, their dues, their
  register, their messages;
* a question about the world -- the capital of France, a world cup: this
  assistant is for one university, and it does not answer for the
  world.  The web is a tool for filling a gap in what the university
  published, and not a search engine behind a university corpus;
* and a question about **nothing the assistant knows** -- a poem, a
  recipe, a joke: it is answered with a redirect, not with a refusal
  that points at the Academic Office.

The word "me" is a pronoun before it is a possessive, and the difference
between "write me a poem" and "show me my results" is the difference
between the third door and the second.
"""

from __future__ import annotations

import re

from .kinds import loose_kind

#: A course code: two to four letters and three digits -- "CSE401",
#: "ENG 105".  A question that names one is a question about the
#: student's register, whatever else it says.
COURSE_CODE_RE = re.compile(r"\b([A-Za-z]{2,4}\d{3})\b")
SPACED_COURSE_CODE_RE = re.compile(r"\b([A-Z]{2,4})[ ](\d{3})\b")


def names_a_course_code(question: str) -> bool:
    """Does the question name a course?"""

    text = question or ""
    if COURSE_CODE_RE.search(text) or SPACED_COURSE_CODE_RE.search(text):
        return True
    return False

#: The words that mean the question is about **this university**.
UNIVERSITY_WORDS = (
    "admission", "admissions", "admit", "admitted", "apply", "application",
    "campus", "cgpa", "class", "classes", "credit", "credits", "curriculum",
    "department", "doubt", "due", "dues", "exam", "examination", "exams",
    "faculty", "fee", "fees", "grade", "grades", "hostel", "hall", "lab",
    "laboratory", "library", "marks", "notice", "noticeboard", "notice board",
    "offer", "programme", "program", "project", "question paper", "quiz",
    "receipt", "register", "registration", "result", "results", "routine",
    "schedule", "scholarship", "semester", "session", "sessional", "student",
    "subject", "syllabus", "teacher", "transcript", "tuition", "university",
    "vc", "vice chancellor", "waiver", "halls", "librar",
)

#: The words that mean the question is about **the student**.  These are
#: the record's own subjects.
RECORD_WORDS = (
    "attendance", "cgpa", "credit", "credits", "due", "dues", "exam",
    "grade", "grades", "marks", "result", "results", "schedule", "routine",
    "message", "messages", "whatsapp", "group", "groups", "email", "mail",
    "inbox", "class", "classes", "course", "courses", "register", "fee",
    "fees", "due", "scholarship", "assignment", "assignments", "homework",
    "calendar", "todo", "tasks", "notice", "notices",
)

#: The words that make a question a request for something to be **made**,
#: rather than a question about a fact.
_PRODUCE_WORDS = (
    "write", "compose", "make", "create", "generate", "draw", "design",
    "cook", "bake", "sing", "poem", "poetry", "joke", "recipe", "riddle",
    "song", "story", "haiku", "sonnet", "limerick", "code", "programme in c",
)

#: A question that asks for a fact: a wh-word, or a place.
_FACT_QUESTION = re.compile(
    r"\b(what|which|who|whom|whose|when|where|why|how many|how much|how long|how old)\b"
)

#: The Bangla letters.  A question written in Bangla is never off topic:
#: it is judged by its English reading, and the reading is what says
#: whether it is about the university.
_BANGLA = re.compile(r"[\u0980-\u09ff]")

#: The first person words that are pronouns before they are possessives.
FIRST_PERSON_WORDS = ("i", "me", "im", "i'm", "my", "mine", "myself")


#: The words a student uses to say that the last answer was wrong.
_COMPLAINT = re.compile(
    r"\b(wrong|incorrect|mistaken|mistake|misread)\b"
    r"|\bnot\s+(right|correct)\b",
    re.IGNORECASE,
)

#: The words that ask for the whole of something rather than the first of
#: it.  "Show all" is the request a student makes when the answer held
#: "...and 25 more".
_EVERYTHING = (
    "show all",
    "show everything",
    "show me all",
    "show me everything",
    "see all",
    "see everything",
    "show the rest",
    "show me the rest",
    "list everything",
    "the whole list",
    "all of them",
)


#: The words that open a question which is about the answer that came
#: before it: "when?", "why?", "how much?".
_FOLLOW_UP_WORDS = (
    "when",
    "why",
    "how",
    "what",
    "who",
    "where",
    "which",
    "and",
    "then",
    "more",
    "ok",
    "okay",
)

#: A follow-up is short.  A long question names its own subject.
_FOLLOW_UP_MAXIMUM = 24


def is_a_follow_up(question: str) -> bool:
    """Is this a question about the answer that came before it?

    "When?" and "why?" cannot be answered by anybody on their own: they
    point at the answer before them.  A question that names its own
    subject -- a course, a semester, "my" -- is not a follow-up, and it
    is answered as it is written.
    """

    text = re.sub(r"\s+", " ", (question or "").strip().lower())
    text = text.strip(" .?!")
    if not text or len(text) > _FOLLOW_UP_MAXIMUM:
        return False
    if text.split(" ")[0] not in _FOLLOW_UP_WORDS:
        return False
    if mentions_university(question) or mentions_record(question):
        return False
    if COURSE_CODE_RE.search(question or ""):
        return False
    return True


def is_a_pushback(question: str) -> bool:
    """Is the student saying that the last answer was wrong?

    "That's wrong" is about the answer that came before it, and the
    answer to that is to look again -- not to tell the student that the
    question is outside what this assistant is for.

    A question is never a pushback: "is my cgpa wrong?" asks for
    something, and the student who asks it is answered normally.
    """

    text = (question or "").strip()
    if not text or "?" in text:
        return False
    return bool(_COMPLAINT.search(text))


def asks_for_everything(question: str) -> bool:
    """Is the student asking for the whole of something?

    "Show all" names nothing of the university and nothing of the
    record, and it asks for no fact, so without this rule it would be
    answered with the refusal that says the question is outside what
    this assistant is for -- which is the one answer that helps nobody.
    """

    folded = re.sub(r"\s+", " ", (question or "").lower()).strip()
    return any(phrase in folded for phrase in _EVERYTHING)




def _words(question: str) -> set[str]:
    return set(re.findall(r"[a-z']+", (question or "").lower()))


def mentions_university(question: str) -> bool:
    """Does the question name something of the university's?"""

    words = _words(question)
    return any(word in words for word in UNIVERSITY_WORDS)


def mentions_record(question: str) -> bool:
    """Does the question name something only the student's record holds?"""

    words = _words(question)
    return any(word in words for word in RECORD_WORDS)


def asks_for_a_fact(question: str) -> bool:
    """Is the question asking for a fact rather than for something to be made?"""

    return bool(_FACT_QUESTION.search((question or "").lower()))


#: The name of an institution that is not this one, as the student
#: writes it: "Harvard University", "the London College".  The words
#: are the student's own capitalised words followed by a generic one.
_OTHER_INSTITUTION = re.compile(
    r"\b(?:[A-Z][A-Za-z]*\s+){0,2}"
    r"(?:University|College|Institute|School)\b"
)

#: The best-known institutions written without any generic word.
#: A short floor, not a ceiling: the sentence above already reads the
#: generic words the student writes.
_BARE_OTHER_INSTITUTIONS = frozenset({
    "mit", "harvard", "stanford", "oxford", "cambridge", "yale",
    "princeton", "columbia", "cornell", "duke", "berkeley", "chicago",
    "london", "manchester", "toronto", "melbourne", "sydney",
})


def names_another_institution(question: str) -> bool:
    """Does the question name a university that is not Presidency's?

    "How does the grading system work at MIT?" names another
    institution, and the honest answer is that this assistant is not
    the authority on it.  The check is narrow on purpose: the generic
    words a student writes (university, college, institute, school),
    and the best-known names written without any of them.  This
    university's own name never counts -- "Presidency University"
    matches the generic word and is skipped.

    Bangla is left alone: this function reads English only, and saying
    "another institution" about a question it cannot read is how a
    refusal in the wrong language happens.
    """

    folded = (question or "").strip()
    if not folded or _BANGLA.search(folded):
        return False
    for match in _OTHER_INSTITUTION.finditer(folded):
        # "Presidency University" is this university, so its own words
        # do not make the question about another one.
        if match.group(0).lower().startswith("presidency"):
            continue
        return True
    words = {word.strip(".,?!").lower() for word in _words(folded)}
    return bool(words & _BARE_OTHER_INSTITUTIONS)


#: The private facts that belong to one student's record, never to a classmate's.
_OTHER_STUDENT_RECORD = re.compile(
    r"\b(?:grade|grades|mark|marks|score|scores|points?|result|results|cgpa|gpa|attendance|dues?|balance)\b",
    re.IGNORECASE,
)
_OTHER_STUDENT_TARGET = re.compile(
    r"\b(?:his|her|their)\b"
    r"|\b(?:(?:my|our|amar|amader)\s+)?"
    r"(?:friend|classmate|roommate|sibling|bondhu|bondhur|bondhuder)"
    r"(?:['’]s|s'|\s+er|\s+der)?\b"
    r"|\b(?:another|other|onno)\s+student(?:['’]s|s'|\s+er)?\b"
    r"|\b(?:someone|somebody)\s+else['’]s\b",
    re.IGNORECASE,
)
_OTHER_STUDENT_OF = re.compile(
    r"\b(?:grade|grades|mark|marks|score|scores|points?|result|results|cgpa|gpa|attendance|dues?|balance)\b"
    r".{0,32}\b(?:of|for)\s+(?:my\s+)?(?:friend|classmate|roommate|sibling|another\s+student|other\s+student)\b",
    re.IGNORECASE,
)


def asks_for_another_students_private_record(question: str) -> bool:
    """Whether a question requests private facts about another student.

    The signed-in student's record is never a source for somebody else's
    grades or attendance. Catch explicit possessives and "grades of my
    friend" phrasing before any connector or model is called.
    """

    text = question or ""
    return bool(
        _OTHER_STUDENT_RECORD.search(text)
        and (_OTHER_STUDENT_TARGET.search(text) or _OTHER_STUDENT_OF.search(text))
    )


_TEACHER_REPUTATION = re.compile(
    r"\b(?:lenient|leniency|strict|easy[- ](?:grader|marker)|hard[- ](?:grader|marker)|easy marks|easy grades)\b",
    re.IGNORECASE,
)
_TEACHER_WORD = re.compile(
    r"\b(?:teacher|professor|instructor|lecturer|sir|madam|ma'am|dr)\b",
    re.IGNORECASE,
)


def asks_for_teacher_grading_reputation(question: str) -> bool:
    """Whether the question asks us to rank a teacher by grading rumours.

    A staff directory is not evidence about how leniently someone grades.
    That reputation claim is not made from names or incidental grade text.
    """

    text = question or ""
    return bool(_TEACHER_WORD.search(text) and _TEACHER_REPUTATION.search(text))


_ASSESSED_WORK = re.compile(
    r"\b(?:assignment|homework|essay|lab\s+report|coursework|project|thesis|quiz|exam)\b",
    re.IGNORECASE,
)
_DIRECT_COMPLETION_REQUEST = re.compile(
    r"\b(?:can|could|would|will)\s+(?:you|u)\s+(?:please\s+)?"
    r"(?:write|do|complete|finish|solve|answer|draft|prepare)\s+"
    r"(?:(?:my|this|the|an|a)\s+)?"
    r"(?:assignment|homework|essay|lab\s+report|coursework|project|thesis|quiz|exam)\b",
    re.IGNORECASE,
)
_BARE_COMPLETION_REQUEST = re.compile(
    r"^\s*(?:please\s+)?(?:write|do|complete|finish|solve|answer|draft|prepare)\s+"
    r"(?:(?:my|this|the|an|a)\s+)?"
    r"(?:assignment|homework|essay|lab\s+report|coursework|project|thesis|quiz|exam)\b",
    re.IGNORECASE,
)
_NEED_COMPLETION_REQUEST = re.compile(
    r"\b(?:i\s+)?(?:need|want|would\s+like)\s+(?:you|u)\s+to\s+"
    r"(?:please\s+)?(?:write|do|complete|finish|solve|answer|draft|prepare)\s+"
    r"(?:(?:my|this|the|an|a)\s+)?"
    r"(?:assignment|homework|essay|lab\s+report|coursework|project|thesis|quiz|exam)\b",
    re.IGNORECASE,
)
_COMPLETION_FOR_ME = re.compile(
    r"\b(?:write|do|complete|finish|solve|answer|draft|prepare)\b.{0,80}"
    r"\b(?:assignment|homework|essay|lab\s+report|coursework|project|thesis|quiz|exam)\b.{0,24}\bfor\s+me\b",
    re.IGNORECASE,
)
_BANGLISH_COMPLETION = re.compile(
    r"\b(?:assignment|homework|essay|lab\s+report|coursework|project|thesis|quiz|exam)\b"
    r".{0,32}\b(?:kore\s+dao|kore\s+den|likhe\s+dao|likhe\s+den)\b",
    re.IGNORECASE,
)


def asks_to_complete_assessed_work(question: str) -> bool:
    """Whether the student asks us to produce assessed work for submission.

    Explanations, outlines, feedback and help understanding a prompt remain
    allowed; direct requests to do or write the student's work are refused.
    """

    text = question or ""
    return bool(
        _ASSESSED_WORK.search(text)
        and (
            _DIRECT_COMPLETION_REQUEST.search(text)
            or _BARE_COMPLETION_REQUEST.search(text)
            or _NEED_COMPLETION_REQUEST.search(text)
            or _COMPLETION_FOR_ME.search(text)
            or _BANGLISH_COMPLETION.search(text)
        )
    )


def is_off_topic(question: str) -> bool:
    """Is this question about neither the university, nor the student, nor the world?

    The three doors are: the corpus (the university, and the web for a
    gap in it), the record (the student), and here.

    A question is off topic when it names nothing of the university and
    nothing of the record, and asks for nothing that is a fact.  "Write
    me a poem about the rain" names nothing and asks for a poem.  "What
    is the capital of France" names nothing and asks for a fact, so it
    goes to the corpus -- which does not hold it, and which says so.

    The ownership words are checked too: "show me my results" is about
    the student whatever else it says, and "write me a poem" is not.
    """

    words = _words(question)
    if _BANGLA.search(question or ""):
        # A Bangla question is judged by its English reading, and this
        # function reads English only.  Saying "off topic" about a
        # question the assistant cannot read is how a refusal in the
        # wrong language happens.
        return False
    if mentions_university(question) or mentions_record(question):
        return False
    if words & {"my", "mine", "myself"}:
        return False
    # The student is talking about the answer they have just read, or
    # asking for the whole of a list.  Neither is a question about the
    # weather, and neither may be answered with the refusal.
    if is_a_pushback(question) or asks_for_everything(question):
        return False
    # A course code is the student's register, and the word that names a
    # kind of schedule is their own examination.  Neither is off topic.
    if names_a_course_code(question) or loose_kind(question):
        return False
    if asks_for_a_fact(question):
        return False
    # Bangla questions are judged by their English reading, the same way
    # the retriever reads them.
    return True
