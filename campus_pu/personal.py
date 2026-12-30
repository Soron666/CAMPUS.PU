"""The personal layer: the student's own records, as evidence.

CAMPUS.PU answers from the university's public documents.  A personal
assistant has to answer from *your* documents too -- your attendance,
your results, your assignments, your calendar -- and it has to say which
is which, because a fact about you and a fact about the university are
not the same kind of fact.

So this module does three things:

1. **Decides whether a question is personal.**  "What is the tuition fee
   for BSc in CSE?" is a university question.  "How much have I missed?"
   is a personal one.  The decision is by keyword, and it is
   deliberately conservative: a question that is not personal is
   answered from the corpus exactly as before.

2. **Collects the personal evidence**, from the connectors the student
   has authorised: their own SIMS record, their Google Classroom
   coursework, their calendar, their Zoom meetings.

3. **Returns it as citable passages**, labelled ``P1``, ``P2`` ..., so a
   citation can say "your SIMS record" and mean it.

Everything here runs against the signed-in user's own credentials.  A
personal question from one student can only ever reach that student's
own records.
"""

from __future__ import annotations

import datetime
import difflib
import json
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Iterable

from . import bilingual
from .commands import is_assignment, state_in_words
from . import class_links as class_links_api
from . import matching
from .bilingual import GLOSSARY
from .integrations import google as google_api
from .integrations import google_pages
from .integrations import google_session as google_session_api
from .integrations import sims as sims_api
from .integrations import whatsapp as whatsapp_api
from .integrations import zoom as zoom_api
from .integrations.google_pages import course_is
from .kinds import loose_kind
from .refresh import SOURCE_INTERVALS as _SOURCE_INTERVALS
from . import scope
from .textproc import content_tokens, stem

#: Which subjects a question can be about, and the words that mean it.
#: The words are matched on the whole word, case-insensitively.
TOPICS: dict[str, tuple[str, ...]] = {
    "attendance": (
        "attendance", "attended", "absent", "absentism", "missed", "present",
        "percentage", "how many classes",
    ),
    "results": (
        "result", "results", "grade", "grades", "cgpa", "gpa", "marks", "score",
        "scores", "transcript", "performance", "completed",
        "completed course", "completed courses", "last semester", "last semister",
        # "How many credits have I earned?" read no topic at all, so the
        # assistant never asked SIMS for the credit total it was being
        # asked about.  The triggers are phrases and not the bare word
        # "credit": "credit transfer" is a university question, and one
        # word cannot tell the two apart.
        "credit earned", "credits earned", "how many credits", "total credits",
        "credits taken", "credits completed", "credit hour", "credit hours",
    ),
    "schedule": (
        "schedule", "timetable", "routine", "class time", "when do i have",
        "what class", "today's class", "period",
        # "When is my next class?" and "which room is my class in?" are
        # both questions about the student's own timetable, and both were
        # reading no topic at all -- so the assistant never asked SIMS
        # for the schedule it was being asked about and answered from
        # the corpus instead.  The triggers are phrases: "room" on its
        # own is a university's room, and only "my room" is the
        # student's.
        "next class", "next classes", "class room", "my room", "room number",
        "which room", "what room", "my teacher", "who teaches", "which teacher",
        "course teacher", "my faculty",
    ),
    "exam": ("exam", "examination", "question paper", "routine of exam", "midterm", "final"),
    "fees": (
        "fee", "fees", "payment", "paid", "pay", "due", "dues", "bill",
        "bills", "money", "tuition", "waiver", "outstanding", "arrears",
        "scholarship", "instalment", "statement", "balance", "owe",
    ),
    "courses": (
        "register", "registered", "registration", "enrolled", "enrolment",
        "enrollment", "courses", "course", "subjects", "taking", "semester",
        "registered courses", "registered course",
        # "Do I have any elective left to choose?" is a question about the
        # courses the student is taking, and it read no topic at all.
        "elective", "electives",
    ),
    "coursework": (
        "assignment", "assignments", "homework", "classroom", "deadline",
        "submission", "quiz", "coursework", "due this week",
        # The words a student uses for handing the work in.  "CSE403.17
        # i have turned in" read no topic at all, so the classroom was
        # never read and the answer came from the schedules -- the exam
        # rows, not the assignment the student was asking about.
        "turned in", "turned it in", "handed in", "submitted", "submit",
        # What the teacher **posts** is a question about the coursework
        # too, and it was not read at all: a course's exam syllabus and
        # the topics the exam will be asked on are a post, and "CSE437
        # final exam syllabus" was answered with last term's exam
        # schedule while the teacher's own post about it sat unread.
        "syllabus", "post", "posted", "announcement", "announcements",
        "suggestion", "suggestions", "material", "materials",
        # "What have I missed?" is a question about both: the classes and
        # the assignments.  Both halves are asked for, and the record
        # answers neither one silently -- it says which page is missing.
        "missed", "miss",
    ),
    "calendar": (
        "meeting", "meetings", "schedule a meeting", "calendar", "event",
        "appointment", "today",
    ),
    "zoom": ("zoom", "video call", "video meeting"),
    # A student says "messages", "chat" and "inbox" for their own phone
    # and does not say "WhatsApp": "any new messages?" and "what is in
    # my inbox?" read no topic at all, so the messages of their own
    # groups were never read and the question was answered from the
    # web -- which cannot hold a group's messages.  These are the
    # words, so the phone is read.
    "whatsapp": (
        "whatsapp", "group", "group chat", "send it to", "share it",
        "message", "messages", "chat", "chats", "inbox", "unread",
    ),
    # The links a teacher sends for a class: the sheet of the class, the
    # meeting of the class, the Zoom room of the class.  No university
    # has "the class sheet" -- a teacher's class does, and it is on the
    # student's own phone.
    #
    # The words are specific on purpose.  A bare "link" is not here:
    # "what is the registration link?" is the admissions page, and a
    # bare "sheet" is not here either, because a question about the
    # university may name one too.
    "classlinks": (
        "class sheet", "class sheets", "attendance sheet", "class link",
        "class links", "meeting link", "meet link", "zoom link",
        "join link", "room link", "google meet", "spreadsheet",
        "spreadsheets", "class drive",
    ),
}

#: Personal subjects that the corpus can also answer.  When a question
#: touches one of these, the personal record is still the better source,
#: but the university documents are worth having beside it.
PERSONAL_SUBJECTS = {
    "attendance": "SIMS",
    "results": "SIMS",
    "schedule": "SIMS",
    "courses": "SIMS",
    "exam": "SIMS",
    "fees": "SIMS",
    "coursework": "Google Classroom",
    "calendar": "Google Calendar",
    "zoom": "Zoom",
    "whatsapp": "WhatsApp",
    "classlinks": "WhatsApp",
}


def _course_weight(course: dict[str, Any] | None) -> int:
    """How much one course of a reading holds."""

    total = 10 * len((course or {}).get("assignments") or [])
    for post in (course or {}).get("posts") or []:
        total += 10 + len(str(post.get("text") or "")) // 100
    return total


def _reading_weight(record: dict[str, Any] | None) -> int:
    """How much a classroom reading holds.

    The classroom is read live, and the reading is not always whole: the
    cards sometimes come back empty, and the stream sometimes comes back
    with the newest post and none of its words.  So a reading is weighed
    -- the courses, the assignments, the posts, and the words in them --
    and a thin one can be recognised and refused.
    """

    total = 0
    for course in (record or {}).get("courses") or []:
        total += 100
        total += _course_weight(course)
    return total


@dataclass
class PersonalSource:
    """One piece of the student's own record, ready to be cited."""

    label: str
    title: str
    text: str
    origin: str = ""
    account: str = ""
    locator: str = ""

    def to_payload(self) -> dict[str, Any]:
        return {
            "label": self.label,
            "chunk_id": f"personal-{self.origin.lower()}-{self.label.lower()}",
            "document": self.title,
            "page": None,
            "section": self.origin,
            "locator": self.locator or self.title,
            "authority": "personal",
            "url": "",
            "alt_urls": [],
            "score": 1.0,
            "lexical_score": 1.0,
            "dense_score": 1.0,
            "snippet": self.text[:280],
        }


@dataclass
class RegisteredCourse:
    """One course the student is registered for.

    The register is the half of the cross-check that the university
    holds: the exam routine says "EEE311, section 16, 2:15 PM", and
    the register says whether EEE311 section 16 is *this* student's
    course or somebody else's.
    """

    code: str
    section: str = ""
    title: str = ""
    semester: str = ""

    def as_text(self) -> str:
        parts = [self.code]
        if self.section:
            parts.append(f"section {self.section}")
        if self.title:
            parts.append(self.title)
        if self.semester:
            parts.append(self.semester)
        return ", ".join(parts)


@dataclass
class PersonalContext:
    """The personal evidence for one question."""

    sources: list[PersonalSource] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    topics: list[str] = field(default_factory=list)
    actions: list[dict[str, Any]] = field(default_factory=list)
    #: The courses the student is registered for, read from SIMS.  This
    #: is what a schedule document is checked against: a row in an exam
    #: routine is the student's own only if the register says so.
    register: list[RegisteredCourse] = field(default_factory=list)
    #: The student's own id, when the account's address carries it.  The
    #: university gives a student an address that is their id, and the
    #: teacher's marks sheet prints that id beside every student's row
    #: -- so it is what says which row of a sheet is the student's own.
    student_id: str = ""
    #: The student's own class schedule, read from SIMS, as schedule
    #: rows.  This is the half of the cross-check that comes from the
    #: record rather than from a document.
    schedule_rows: list[Any] = field(default_factory=list)
    #: The register's rows as raw text.  The credit column of these rows
    #: is what a calculation reads: "if I take three more courses at
    #: three credits each, how many credits will I have" is answered by
    #: adding up a column that is already in hand.
    register_rows: list[str] = field(default_factory=list)
    #: The fee statement's rows as raw text, for the same reason: the
    #: amount the student owes is a number on a row.
    fee_rows: list[str] = field(default_factory=list)
    #: The profile's own values as raw text.  The credits behind the
    #: degree are printed there, and they are not the same number as
    #: the credits of the courses being taken this semester.
    profile_values: list[str] = field(default_factory=list)
    #: The exam schedule's rows as raw text, so that a date can be
    #: counted to.
    exam_rows: list[str] = field(default_factory=list)
    #: The pages of the open web that PUPA looked up for this kind of
    #: question before.  They are handed over **apart** from the record's
    #: own passages on purpose: a page from the open web is somebody
    #: else's words, and a note filed among the record's passages would be
    #: read as the university's own statement.
    web_notes: list[dict[str, Any]] = field(default_factory=list)
    #: True when the question was about the student themselves, whatever
    #: the record turned out to hold.  It is what tells the refusal apart
    #: from the corpus one: a question about your own record is not
    #: answered by the university's documents, and saying so would send
    #: the student to the wrong office.
    personal_question: bool = False
    #: True when the question was personal but nobody is signed in, so
    #: there was no record to read.  The answer in that case is to sign
    #: in, not to send the student to the Controller's Office.
    signed_out: bool = False
    #: True when the question was about a subject only the record can
    #: answer -- their results, their attendance, their dues.  The
    #: university's documents cannot hold it, whatever they say about the
    #: subject in general.
    personal_record_question: bool = False
    #: True when the question was about the **contents** of one of the
    #: student's own services -- their WhatsApp, their Classroom, their
    #: calendar.  The university's printed documents do not hold those
    #: contents, so the corpus is not offered for such a question: it
    #: puts the admissions pages in the source list of a question about
    #: a group's messages, and the web puts Meta's blog there.
    service_question: bool = False

    def empty(self) -> bool:
        return not self.sources


def _bangla_topic_triggers() -> dict[str, tuple[str, ...]]:
    """The Bangla words that mean the same subject as an English trigger.

    The list is *derived* from the glossary rather than written out by
    hand, so the two cannot drift apart.  A Bangla word that the
    glossary already translates into one of a topic's triggers is a
    trigger for that topic -- "উপস্থিতি" is the attendance trigger
    because the glossary says it means "attendance", not because
    somebody listed it twice.

    A phrase trigger is matched by the *whole* phrase and not by one of
    its words.  "how many classes" is one trigger, and letting its
    word "many" match on its own made "কত" -- which the glossary
    reads as "how, many, much" -- an attendance trigger, so every
    Bangla question that asked "how much" became a question about
    attendance.  A phrase matches only when the Bangla word's reading
    holds all of it: "প্রশ্নপত্র" reads as "question, paper", and that
    is the phrase "question paper".
    """

    triggers: dict[str, tuple[str, ...]] = {}
    for topic, words in TOPICS.items():
        wanted: set[str] = set()
        phrases: list[set[str]] = []
        for word in words:
            if " " in word:
                phrases.append(set(word.lower().split()))
                continue
            wanted.add(word.lower())
            wanted.add(stem(word))
        found: set[str] = set()
        for bangla, english in GLOSSARY.items():
            reading = {word.lower() for word in english}
            stemmed = {stem(word) for word in reading}
            matched = bool(reading & wanted or stemmed & wanted)
            if not matched:
                matched = any(parts <= reading for parts in phrases)
            if matched:
                found.add(bangla)
                found.add(stem(bangla))
        triggers[topic] = tuple(sorted(found))
    return triggers


#: The Bangla triggers, worked out once.
_BANGLA_TOPIC_TRIGGERS = _bangla_topic_triggers()


#: The days of the week.  A question that names one of them and asks
#: about classes is asking about the *schedule* -- "how many classes do I
#: have on Monday?" -- and not about attendance.
_WEEKDAYS = frozenset(
    {
        "monday", "tuesday", "wednesday", "thursday", "friday",
        "saturday", "sunday",
    }
)


def _attendance_is_actually_the_schedule(question: str) -> bool:
    """Is "how many classes" a question about the timetable, not attendance?

    "How many classes have I missed?" is attendance.  "How many classes do
    I have on Monday?" is the schedule, and it was being answered from
    the attendance page -- which the university does not have -- so the
    student was told their record held nothing when their timetable
    holds the answer.

    The difference is the *day*: a question that names a day is asking
    when the classes are, not how many were skipped.  A question with
    no day and no word about absence is still attendance.
    """

    lowered = (question or "").lower()
    words = {word.strip(".,?!:;\"'()[]") for word in lowered.split() if word}
    if words & _WEEKDAYS:
        return True
    # "today" and "tomorrow" name a day too, and they are not in the
    # weekday list because they are not weekdays.
    if words & {"today", "tomorrow", "weekend", "weekday"}:
        return True
    return False


#: The words that mean "what has just arrived".
_NEWEST_WORDS = ("new", "newest", "latest", "recent", "update", "updates")

#: The services a student can ask about, and the question the short
#: form of each of them means.
_FRAGMENT_QUESTIONS: dict[str, str] = {
    "classroom": "What is the newest post in each of my Google Classroom courses?",
    "whatsapp": "What is the newest message in each of my WhatsApp groups?",
    "inbox": "What is the newest message in my inbox?",
    "messages": "What is the newest message in each of my chats?",
    "calendar": "What is the next event on my calendar?",
    "schedule": "What is my next class?",
}


def asked_question(question: str) -> str:
    """The question the model is given, when the student typed a fragment.

    "classroom new" is two words and no question mark, and it means
    "what is new in the classroom?".  A model that cannot read a
    fragment decides it does not know what is being asked, and it
    declines -- with the answer sitting in the passages, which is the
    worst way to be wrong.

    So a fragment is turned into the question it means.  The student's
    own words are left alone wherever they already are a question, and
    the gate still judges the words the student actually used: this is
    only about what the model reads.
    """

    text = (question or "").strip()
    if not text or "?" in text:
        return text
    words = [word for word in re.findall(r"[a-z']+", text.lower()) if word]
    if len(words) > 4:
        return text
    if not any(word in _NEWEST_WORDS for word in words):
        return text
    for service, asked in _FRAGMENT_QUESTIONS.items():
        if service in words:
            return asked
    return text


#: The kinds of thing the Classwork tab holds, and the word each of
#: them is called by.  The tab holds assignments and materials, and
#: calling a lecture slide an assignment tells the student they have
#: work to do that they do not have.
_WORK_LABELS: dict[str, str] = {
    "assignment": "Assignment",
    "question": "Question",
    "material": "Material",
    "topic": "Topic",
    "announcement": "Announcement",
    "project": "Project",
    "quiz": "Quiz",
}


def detect_topics(question: str) -> list[str]:
    """Which personal subjects a question is about.

    The words are matched on the whole word, case-insensitively, with the
    punctuation taken off first: "How much have I missed?" ends in a
    question mark, and a trigger that still carries its question mark
    never matches anything.  That is not a hypothetical -- it is why
    "What is my attendance?" read no topic at all and the assistant
    never asked SIMS for the attendance it was being asked about.

    A misspelling is a misspelling, not a different question.  Students
    type "semister" and "cources" -- and "what are my completed
    cources" found no topic at all, so the assistant never asked SIMS for
    the courses it was being asked about and answered from the corpus
    instead.  A word that is close enough to a trigger counts, and the
    closeness is deliberately tight: one or two letters in a word of five
    or more.  "result" and "results" are the same subject and are both
    in the list already; the fuzzy match is for the ones that are not.

    A Bangla question is read the same way.  The triggers come from the
    glossary, so "আমার উপস্থিতি" is the attendance question, and the
    assistant asks SIMS for the attendance instead of answering from
    the corpus the way it would have before.
    """

    lowered = (question or "").lower()
    words = {word.strip(".,?!:;\"'()[]") for word in lowered.split() if word}
    for aliases in bilingual.banglish_groups(question).values():
        words.update(word.lower() for word in aliases)
    topics: list[str] = []
    for topic, triggers in TOPICS.items():
        for trigger in triggers:
            if " " in trigger:
                # A phrase: it has to appear in the question as it is.
                if trigger in lowered:
                    topics.append(topic)
                    break
            elif trigger in words:
                topics.append(topic)
                break
        else:
            # The same topic, said in Bangla.
            bangla = _BANGLA_TOPIC_TRIGGERS.get(topic, ())
            if any(word in bangla for word in words):
                topics.append(topic)
                continue
            # No trigger matched exactly.  Before giving up, look for a
            # word that is nearly a trigger.
            for word in words:
                if len(word) < 5:
                    # Short words are too easy to match by accident.
                    continue
                close = difflib.get_close_matches(
                    word, triggers, n=1, cutoff=0.82
                )
                if close:
                    topics.append(topic)
                    break

    # "How many classes do I have on Monday?" is a question about the
    # timetable.  It was reading as attendance -- because "how many
    # classes" is an attendance trigger -- and SIMS has no attendance
    # page, so the student was told their record held nothing when it
    # holds every class they have to sit.  The schedule is the page that
    # answers it, so the schedule is added and the attendance is
    # dropped.
    if "attendance" in topics and _attendance_is_actually_the_schedule(question):
        topics.remove("attendance")
        if "schedule" not in topics:
            topics.append("schedule")

    # A course code in the question is a question about the register.
    # "I dont have ENG 105" says nothing that is a topic word -- no
    # "course", no "register", no "taking" -- so it read no topic at
    # all, the register was never read, and the student was told their
    # record held nothing.  The code is the subject: the question is
    # about whether that course is on the register, and the register is
    # what answers it.
    #
    # Unless the question is about the **work** in that course.  "What
    # do I need to include in the assignment for CSE403?" is not about
    # the register -- the classroom holds the answer -- and reading the
    # register, the timetable and the profile beside it is noise.  The
    # model was handed six passages for that question and answered none
    # of them; what the student read was the six passages quoted one
    # after another.
    if (
        "courses" not in topics
        and "coursework" not in topics
        and _course_codes_in(question)
    ):
        topics.append("courses")

    # The word that names a kind of schedule -- "theory", "lab" -- is a
    # question about the student's own examination, so the register is
    # read and the rows of the schedule are marked as theirs or not.
    if "exam" not in topics and "schedule" not in topics and loose_kind(question):
        topics.append("exam")
    return topics


#: Words that mean the student is asking about what is *finished*, not
#: about what is being taken right now.  "What are my completed courses?"
#: and "what courses am I taking?" are two different questions and they
#: have two different answers in the record.
#:
#: "pass" and "passes" are in this list, and not only "passed".  "Which
#: courses did I pass in the last semester?" was not recognised as a
#: question about the *results* page, so the results were never read and
#: the student was told their record held none.
_COMPLETED_WORDS = (
    "completed", "complete", "finished", "passed", "pass", "passes",
    "cleared",
)


#: The topics only the student's own record can answer.  A question
#: about one of these cannot be answered from the university's documents,
#: whatever the corpus has to say about the subject in general.
#:
#: The narrowing matters.  "How much is my semester fee due?" needs the
#: record, and "Fees are payable per semester" is not an answer to it.
#: But "What do I need to bring to admission?" also says "I", and that
#: one is a public question -- so the narrowing is on the topic, not on
#: the pronoun.
#:
#: "calendar" is in the list because the university publishes an
#: **academic** calendar and the student has a calendar of their own.
#: "What is on my calendar?" was answered with the academic calendar's
#: "0 scheduled activities" while the student's own calendar could not
#: be read -- a confident answer about the wrong calendar.  The
#: narrowing does not touch "what is the academic calendar?", which is
#: not a question about the student.
RECORD_TOPICS = frozenset(
    {
        "attendance",
        "results",
        "courses",
        "exam",
        "fees",
        "schedule",
        "coursework",
        "calendar",
    }
)


def _mentions_completed(question: str) -> bool:
    lowered = (question or "").lower()
    words = {word.strip(".,?!:;\"'()[]") for word in lowered.split() if word}
    return any(word in words for word in _COMPLETED_WORDS)


#: A course code: two to four letters and three digits -- "CSE401",
#: "EEE311", "MAT121".  The letters are matched without regard to case,
#: because a student types "cse322" as often as "CSE322" and the
#: lower-case one has to reach the same row.
_CODE_RE = re.compile(r"\b([A-Za-z]{2,4}\d{3})\b")

#: The same code written with a space: "ENG 105", "CSE 401".  A student
#: typing on a phone separates the letters from the digits, and
#: "I dont have ENG 105" named no course at all -- so the register was
#: never read and the student was told their record held nothing.
#:
#: The letters of this form have to be **upper case**.  The rule exists
#: so that "the 105 deadline" is not read as a course called THE105.
_CODE_SPACED_RE = re.compile(r"\b([A-Z]{2,4})[ ](\d{3})\b")

#: A course number with no letters: "my marks 403".  A student typing on
#: a phone leaves the letters off as often as not, and the number is
#: matched against the codes the **record** holds -- so a number that
#: is not a course (a room, a page) matches nothing.  It is read only
#: where the question is about a result, because "room 403" is a room.
_BARE_CODE_RE = re.compile(r"\b(\d{3})\b")


def _course_codes_as_written(question: str) -> list[tuple[str, str]]:
    """The course codes of a question, as the student wrote them.

    "ENG 105" is written with a space and "CSE401" is not, and the
    answer has to use the spelling the student used -- so the pair is
    (the code to match on, the code to write).
    """

    written: list[tuple[str, str]] = []
    for match in _CODE_RE.finditer(question or ""):
        written.append((match.group(1).upper(), match.group(1).upper()))
    for match in _CODE_SPACED_RE.finditer(question or ""):
        written.append((f"{match.group(1)}{match.group(2)}", f"{match.group(1)} {match.group(2)}"))
    return written


def _codes_in_text(text: str) -> list[str]:
    """The course codes a piece of text holds, in upper case."""

    codes = {match.group(1).upper() for match in _CODE_RE.finditer(text or "")}
    codes.update(
        f"{match.group(1)}{match.group(2)}"
        for match in _CODE_SPACED_RE.finditer(text or "")
    )
    return sorted(codes)


def _one_character_out(wanted: str, available: str) -> bool:
    """Are these the same course, with one letter typed wrong?

    "my CSC 403 result" is "my CSE403 result" with a letter gone
    wrong on a phone keyboard, and the record holds CSE403.  A student
    is not helped by being told their record holds no result for a
    course they are sitting in.

    The closeness is deliberately tight: **one letter**, and only among
    the codes the record actually holds.  CSE403 and CSE404 are two
    courses and stay two courses -- and so are CSE403 and CSE401, which
    differ by a **digit** and are just as much two courses.  The letters
    of a course code are what a keyboard gets wrong; a number is not.
    """

    if len(wanted) != len(available) or wanted == available:
        return False
    differing = [a for a, b in zip(wanted, available) if a != b]
    if len(differing) != 1:
        return False
    return differing[0].isalpha()


#: The columns a result row is broken into, in the order the student
#: reads them: the term it was got in, the course, its title, the
#: section, the credit and the grade.  A row that carries no value for
#: a column says "not given" rather than leaving the cell empty -- the
#: house rule for a table, and a cell that is blank reads as a mistake.
_RESULT_COLUMNS = (
    ("term", ("Term",)),
    ("code", ("Course", "Code")),
    ("title", ("Title", "Course Title")),
    ("section", ("Section",)),
    ("credit", ("Credit",)),
    ("grade", ("Grade",)),
)


def _result_row_cells(label: str) -> list[str]:
    """One result row, broken into the columns a table wants.

    The SIMS row is "Spring-24 -- Course: CSE107; Title: Introduction
    to Computer Science; Section: 15; Credit: 3.00; Grade: A".  The
    term is written before the first colon and the rest are labelled
    values.  The row is broken into cells so that the passage can be a
    table: forty-four rows of "Course: ...; Grade: ..." arrived as one
    passage and the model crammed them into a single sentence, and a
    table with the record's own columns is what the record actually is.
    """

    cells = ["not given"] * len(_RESULT_COLUMNS)
    text = str(label or "").strip()
    if not text:
        return cells
    # The term, when the row carries one: the part before the first
    # " -- " or before the first colon, when it is not a labelled value.
    term = ""
    head = text.split(" -- ", 1)[0] if " -- " in text else ""
    if head and ":" not in head:
        term = head.strip()
    else:
        first, _, rest = text.partition(":")
        if ":" in text and first.strip() and len(first.strip()) < 30:
            term = first.strip()
    if term:
        cells[0] = term
    # The labelled values, each written as "Label: value".
    for part in text.split(";"):
        part = part.strip()
        if ":" not in part:
            continue
        name, _, value = part.partition(":")
        name = name.strip().lower()
        value = value.strip()
        if not value:
            continue
        for index, (key, aliases) in enumerate(_RESULT_COLUMNS):
            if any(name == alias.lower() for alias in aliases):
                cells[index] = value
                break
    return cells


def _result_table(rows: list[list[str]]) -> str:
    """Result rows as a markdown table, one row per course.

    A table is the shape the record actually is, and the model copies
    the shape it is given: a passage of plain lines was crammed into a
    single sentence, while a table with the record's own columns comes
    back as a table.  A row that holds nothing is not in the table.
    """

    headers = ["Term", "Course", "Title", "Section", "Credit", "Grade"]
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join(["---"] * len(headers)) + " |",
    ]
    for row in rows:
        if not any(cell != "not given" for cell in row):
            continue
        lines.append("| " + " | ".join(row) + " |")
    return "\n".join(lines)


def _bare_course_numbers(question: str) -> set[str]:
    """The course numbers a question writes without their letters."""

    return {match.group(1) for match in _BARE_CODE_RE.finditer(question or "")}


def _student_id_of(email: str) -> str:
    """The student's own id, when the account's address carries it.

    The university gives a student an address that is their id:
    "241000001@student.presidency.edu.bd".  So the number in front of
    the @ is the id the record prints -- and the teacher's marks sheet
    prints it too, beside every student's row.  That is what says which
    row of a sheet is this student's own.

    An address that carries no number carries no id, and then the row
    cannot be found this way: a member of the staff has an address as
    well, and it must not be read as somebody's id.
    """

    local = str(email or "").split("@", 1)[0].strip()
    return local if local.isdigit() and 6 <= len(local) <= 12 else ""


def the_course_of_a_bare_number(
    question: str, courses: Iterable[tuple[str, str]]
) -> str:
    """The course a question names by its number alone.

    "my marks 403" is "my CSE403 marks" with the letters left off, the
    way a student types on a phone.  The number is matched against the
    codes the **record** holds, so a number that is not a course
    matches nothing here.

    When several of the record's courses end with the number, the one
    of the **running semester** wins: a student asking "my marks 403"
    means the course they are sitting in now, not the one they took
    last year.  When even that does not tell them apart, nothing is
    narrowed: the whole transcript is better than the wrong course.

    The courses are given as (code, semester) pairs, because the two
    callers hold them differently: the record has the transcript and the
    register, and the answerer has only the register.
    """

    numbers = _bare_course_numbers(question)
    if not numbers:
        return ""
    codes: dict[str, str] = {}
    for code, semester in courses:
        code = str(code or "").strip().upper()
        if code:
            codes.setdefault(code, str(semester or ""))
    matched = {code for code in codes if code[-3:] in numbers}
    if len(matched) <= 1:
        return next(iter(matched), "")
    latest = max((_semester_order(codes[code]) for code in matched), default=0)
    newest = {code for code in matched if _semester_order(codes[code]) == latest}
    return next(iter(newest)) if len(newest) == 1 else ""


def with_the_course_named(question: str, code: str) -> str:
    """The question with the number written as the course it names.

    "my marks 403" is "my marks CSE403": the register says which course
    the number is, and the corpus writes the course that way.  So the
    gate is asked about the question as the corpus writes it, and not
    about a word the corpus never uses -- "403" is not a word in a
    sheet that says "CSE403-17" on every row.

    Only the number the course was matched by is written out.  A
    question that holds another number -- "my marks 403 in room 219" --
    keeps that number as it is.
    """

    if not code:
        return question
    number = code[-3:]
    return re.sub(rf"\b{number}\b", code, question or "")


def _semester_order(name: str) -> int:
    """How late a semester is, so that the running one can be told.

    "Fall-26" is later than "Summer-26", and "Summer-26" is later
    than "Spring-26" -- but the words do not sort that way.  The
    number is the year and the season is the part after it: spring
    first, then summer, then fall.
    """

    text = str(name or "").strip()
    year = ""
    season = ""
    for index, char in enumerate(text):
        if char.isdigit():
            year = text[index:]
            season = text[:index].strip().upper()
            break
    if not year:
        return 0
    seasons = {"SPRING": 1, "SUMMER": 2, "FALL": 3, "AUTUMN": 3}
    try:
        number = int(year)
    except ValueError:
        return 0
    return number * 10 + seasons.get(season, 0)


def _course_codes_in(question: str) -> set[str]:
    """The course codes a question names, in upper case.

    "Which room is my CSE402 class in?" names CSE402, and the record's
    answer to that question is CSE402's row and not any other row.
    """

    codes = {match.group(1).upper() for match in _CODE_RE.finditer(question or "")}
    codes.update(
        f"{match.group(1)}{match.group(2)}"
        for match in _CODE_SPACED_RE.finditer(question or "")
    )
    return codes


#: The field words a student asks about, and the word the record prints
#: the field under.  Used to notice that the row asked about does not
#: carry the field asked for.
_FIELD_LABELS = (
    ("room", "room"),
    ("what time", "time"),
    ("teacher", "teacher"),
    ("faculty", "teacher"),
    ("date", "date"),
    ("which day", "day"),
)


def _missing_fields(question: str, rows: list[Any]) -> list[str]:
    """The fields the question asked for that the shown rows do not carry.

    The record prints a class as "CSE402, section 19, Saturday
    20:35-22:05, taught by rasedulislam" -- and no room.  A student asking
    "which room is my CSE402 class in?" deserves to be told that the
    record does not say, rather than being given room 219 because two
    other classes meet there.

    The test is on the row's own text and not on the whole schedule:
    the room of *another* class is not the room of this one.
    """

    lowered = (question or "").lower()
    present = " ".join(
        str(getattr(row, "text", "") or "") for row in rows
    ).lower()
    missing: list[str] = []
    for word, label in _FIELD_LABELS:
        if word not in lowered:
            continue
        if label in present:
            continue
        if label not in missing:
            missing.append(label)
    return missing

#: The labels SIMS prints for the parts of a registered course.
_REGISTER_LABELS = {
    "code": ("code", "course code", "course"),
    "section": ("section", "sec"),
    "title": ("course title", "title", "course name"),
    "semester": ("semester",),
}


def _parse_register(facts: list[Any]) -> list[RegisteredCourse]:
    """The courses the student is registered for, out of the SIMS rows.

    SIMS prints them as a table, and the reader turns each row into
    labelled values ("No.: 1; Code: CSE401; Course Title: Software
    Engineering; Section: 19; Credit: 3.00; Faculty: sumaiyakarim;
    Semester: Fall-26").  The code is the thing a schedule document
    can be matched against, and the section is the thing that says
    which run of it is the student's.
    """

    register: list[RegisteredCourse] = []
    seen: set[str] = set()

    for fact in facts:
        label = str(getattr(fact, "label", "") or "")
        if not label:
            continue
        match = _CODE_RE.search(label)
        if not match:
            continue
        code = match.group(1).upper()
        parts: dict[str, str] = {}
        for piece in label.split(";"):
            if ":" not in piece:
                continue
            key, _, value = piece.partition(":")
            key = key.strip().lower()
            value = value.strip()
            for name, labels in _REGISTER_LABELS.items():
                if key in labels and name not in parts:
                    parts[name] = value

        # The section is the one thing that cannot be guessed: it is a
        # bare number, and the row may carry several.
        section = parts.get("section", "")
        if not section:
            numbers = re.findall(r"\b(\d{1,3})\b", label)
            section = numbers[-1] if numbers else ""

        if code in seen:
            continue
        seen.add(code)
        register.append(
            RegisteredCourse(
                code=code,
                section=section,
                title=parts.get("title", ""),
                semester=parts.get("semester", ""),
            )
        )

    return register


def _parse_schedule_rows(facts: list[Any]) -> list[Any]:
    """The student's own class schedule, as schedule rows.

    SIMS prints the class schedule the same way it prints the register
    -- one row of labelled values per class -- so the rows are read the
    same way.  They are kept as schedule rows rather than as text
    because the cross-check joins them with the register: a row whose
    section is the register's section is the student's own class.
    """

    from .crosscheck import parse_row

    rows: list[Any] = []
    seen: set[tuple[str, str]] = set()

    for fact in facts:
        label = str(getattr(fact, "label", "") or "")
        if not label:
            continue
        row = parse_row(
            label,
            document="Your class schedule",
            origin="SIMS",
            own_record=True,
        )
        if row is None:
            continue
        key = (row.code, row.section)
        if key in seen:
            continue
        seen.add(key)
        rows.append(row)

    return rows


#: Words that make a question about the *university's rules* rather than
#: about the student.  "What is the attendance policy?" and "how much
#: have I missed?" share a topic word and nothing else, and treating the
#: first as a personal question would send the assistant to the student's
#: SIMS record for a question no SIMS record can answer.
POLICY_WORDS = frozenset(
    {
        "policy", "policies", "rule", "rules", "regulation", "regulations",
        "procedure", "procedures", "criteria", "criterion", "guideline",
        "guidelines", "eligibility", "requirement", "requirements", "penalty",
        "penalties", "system", "form", "forms", "process", "provision",
        "provisions", "clause", "clauses", "section", "sections", "act",
        "acts", "notice", "notices", "announcement", "announcements", "circular",
        "circulars", "portal", "website", "office", "dean", "chairman",
        "provost", "registrar", "calculated", "calculated?", "calculate",
        "computed", "computation", "formula", "derived", "grading",
        "structure", "structured", "distribution", "programme", "program",
        "curriculum", "outline", "syllabus", "declared", "grading",
        # "What happens if I fail a course?" is a question about the
        # university's rule, and it was being sent to the student's own
        # record -- which holds the courses they are taking, not what
        # happens when one is failed.  "failed" is deliberately not in
        # this list: "how many courses have I failed?" is a question
        # about the student.
        "fail", "fails", "failing", "backlog", "repetition",
    }
)

#: The openings that make a question about *the* thing rather than
#: about *your* thing.  "What is the fee?" is the university's fee;
#: "What is my fee?" is yours.  The distinction is the whole of it.
UNIVERSITY_FRAMING = (
    "what is the",
    "what are the",
    "what does the",
    "how is the",
    "how does the",
    "how are the",
    "which office",
    "who is the",
    "where can i",
    # "How do I drop a course?" asks for the university's procedure.
    # A question naming the student's own record ("how can I see my
    # results") is caught by the record phrases before this list.
    "how do i", "how can i", "how to",
    # A hypothetical is a rule, not a fact about the student.  "What
    # happens if I fail a course?" asks what the university does, and
    # the university is the only one who knows.
    "what happens if",
    "what will happen if",
    "what happens when",
)

#: Phrases that are personal even when a policy word is present, because
#: they name the student's own record rather than the rule about it.
PERSONAL_RECORD_PHRASES = (
    "my attendance", "my cgpa", "my gpa", "my result", "my results",
    "my mark", "my marks", "my grade", "my grades", "my score", "my scores",
    "my fee", "my fees", "my dues", "my schedule", "my timetable", "my routine",
    "my exam", "my exams", "my assignment", "my assignments", "my homework",
    "my submission", "my submissions", "my transcript", "my credit",
    "my courses", "my classes",
)


#: The subjects that exist only for one student.  A question about one
#: of them is about the student even when it does not say "my": there is
#: no such thing as *the* attendance of a university, and "ফলাফল কত?"
#: ("result, how much?") means the student's own result.
_STUDENT_ONLY_TOPICS = frozenset(
    {"attendance", "results", "coursework", "classlinks"}
)

#: The Bangla words of a question, as they are written.
_BANGLA_WORD = re.compile(r"[\u0980-\u09FF]+")


def _has_question_word(question: str) -> bool:
    """Does the question ask something?

    A bare topic -- "উপস্থিতি", "সিজিপিএ" -- does not.  A question with
    a question word in it does, and a question that asks something about
    a subject is a question about the subject unless it says whose.
    """

    for word in _BANGLA_WORD.findall(question or ""):
        if word in bilingual.QUESTION_WORDS or stem(word) in bilingual.QUESTION_STEMS:
            return True
    for word in re.findall(r"[a-z]+", (question or "").lower()):
        if word in bilingual.QUESTION_WORDS or stem(word) in bilingual.QUESTION_STEMS:
            return True
    return False


def _bare_topic(question: str, topics: list[str]) -> bool:
    """Is the question only the topic -- "attendance?", "cgpa"?

    Every content word of the question has to be a trigger of one of its
    topics.  A question that says anything else -- "how much is the exam
    fee?" -- is a question about the subject, not a bare one.

    The question words of the language do not count.  "ফলাফল কত?" is
    "result, how much?", and it is a student asking about their own
    result; the "how much" is how the question is put, not what it is
    about.
    """

    triggers: set[str] = set()
    for topic in topics:
        for trigger in TOPICS.get(topic, ()):
            if " " in trigger:
                continue
            triggers.add(stem(trigger))
        triggers.update(_BANGLA_TOPIC_TRIGGERS.get(topic, ()))

    content = [
        token
        for token in content_tokens(question)
        if token not in bilingual.QUESTION_WORDS
    ]
    if not content:
        return False
    return all(token in triggers for token in content)


#: The words that join two questions into one line.  "What are my CGPA
#: and my attendance?" is two questions, and they have two different
#: answers -- one of which may be in the record and the other not.
_CONJUNCTIONS = (" and ", " & ", " plus ", " also ")


def question_has_parts(question: str) -> bool:
    """Does the question ask more than one thing?

    "What are my CGPA and my attendance?" is two questions on one line.
    They have two different answers, and one of them may be in the
    record when the other is not -- SIMS holds the CGPA and has no
    attendance page at all.  Refusing the whole line because of the half
    that is missing throws away the half that can be answered.
    """

    lowered = (question or "").lower()
    for conjunction in _CONJUNCTIONS:
        if conjunction not in lowered:
            continue
        # **The two halves have to be about different things.**  The word
        # "and" is also part of a course title -- "263 CSE403.17 Internet
        # and Web Technologies" -- and a question read as two parts is
        # answered with every passage of the record quoted one after
        # another: the courses, the timetable, the profile, the register
        # and the classroom, for a question about one assignment.
        #
        # So the halves are read apart, and the question has parts only
        # when each half carries a subject the other half does not.  "my
        # grades and my grade" is one question: the same subject twice.
        left, _, right = lowered.partition(conjunction)
        left_topics = set(detect_topics(left))
        right_topics = set(detect_topics(right))
        if left_topics - right_topics and right_topics - left_topics:
            return True
    return False


#: The programmes the university awards.  A question about **the
#: programme's** fees is a question about the university, and one about
#: **my** fees is a question about the student.
_PROGRAMMES = (
    "msc", "mba", "llb", "bss", "mfa", "mcom", "mfl", "ma", "bba", "bsc",
)

#: The words that make a question about a programme the *student's*:
#: "my MSc fee", "the fees I owe".
_PERSONAL_POSSESSIVE = (
    "my", "mine", "i owe", "i owe", "i have paid", "i paid", "i have to pay",
    "i am paying",
)

#: The phrases that ask for something to be told.  A request is not a
#: possessive: in "can you please tell me about the scholarship?" the
#: "me" belongs to the request, not to the scholarship.
#:
#: The word "me" on its own was enough to send a question to the
#: student's own record, and the record holds no scholarship scheme --
#: so "tell me about the scholarship" was answered with "I could not find
#: that in your own record", while the waiver table was sitting in the
#: corpus.  A request with no possessive in it is a question about the
#: university.
_REQUEST_PHRASES = (
    "tell me", "show me", "give me", "let me know", "inform me",
    "explain", "describe", "tell me about", "information about",
    "details about", "anything about",
)

#: The words that say the student is the owner of what is asked about.
#: A request phrase next to one of these is still a personal question:
#: "show me my results" is the student's results.
_OWNERSHIP_WORDS = (
    "my", "mine", "myself", "i", "i'm", "im", "am i", "do i", "did i",
    "have i", "had i", "will i", "can i", "should i", "i owe", "i paid",
    "i have paid", "i am paying", "i have to pay", "i am taking",
    "i am doing", "i took", "i have taken", "i failed", "i passed",
    "আমার", "আমি", "আমাকে", "আমাদের",
)


#: The words that name the document a student is asking for: a routine,
#: a schedule, a timetable.  "Give me the exam routine" is a request for
#: the student's own routine, and a request for the university's fee
#: table is not.
_SCHEDULE_WORDS = (
    "routine", "schedule", "timetable", "class schedule", "exam routine",
)


def _asks_for_a_schedule(lowered: str) -> bool:
    """Is this a request for a schedule -- the student's own?"""

    return any(word in lowered for word in _SCHEDULE_WORDS)


def _is_fragment(question: str) -> bool:
    """Is this question too short to say what it is about?

    "only 18" and "theory" are two words: they are a continuation of
    something the student has already said, and what they continue is
    in the conversation, not in the question.
    """

    return len((question or "").split()) <= 3


def _asks_about_a_programme(question: str) -> bool:
    """Is the question about one of the university's programmes?

    "What is the semester fee of BSc in CSE?" and "What are the fees for
    MSc?" are questions about what the university charges.  They were
    being sent to the student's own record, which holds what *this
    student* owes, and the student was told their record held no such
    fee -- while the fee table was sitting in the corpus.

    The possessive is what tells the two apart: "my MSc fee" is about
    the student and "the MSc fee" is about the programme.
    """

    lowered = (question or "").lower()
    words = set(re.findall(r"[a-z]+", lowered))
    if not words & set(_PROGRAMMES):
        return False
    if any(marker in lowered for marker in _PERSONAL_POSSESSIVE):
        return False
    return True


def _has_ownership(question: str) -> bool:
    """Does the question say the student is the owner of what it asks about?

    "Show me my results" owns the results.  "Tell me about the
    scholarship" does not own the scholarship -- it asks what the
    university does about scholarships, and the university is the one
    that publishes that.
    """

    lowered = (question or "").lower()
    words = set(re.findall(r"[a-z']+", lowered))
    if words & set(_OWNERSHIP_WORDS):
        return True
    # The multi-word forms, which the word set above cannot hold.
    return any(
        phrase in lowered
        for phrase in ("i owe", "i paid", "i have paid", "i am paying",
                       "i have to pay", "i am taking", "i took")
    )


#: The services the student connects, and the words that mean "what is
#: **in** it" rather than "what is it".
#:
#: A question about the contents of one of these is a question about the
#: student: "what is the latest on WhatsApp?" is a question about their
#: phone, not about the world.  The web answered it with the news from
#: Meta's blog -- a list of new features in WhatsApp 2026 -- while the
#: student's own messages sat in the record, unread.
SERVICE_CONTENTS: dict[str, tuple[str, ...]] = {
    "whatsapp": (
        "message", "messages", "chat", "chats", "group", "groups",
        "update", "updates", "latest", "notification", "notifications",
        "inbox", "sent", "received", "said", "writing",
    ),
    "zoom": ("meeting", "meetings", "record", "recording", "link"),
    "classroom": (
        "assignment", "assignments", "homework", "submission", "quiz",
        "announcement", "announcements", "post", "posts",
        # "What is new in the classroom?" is a question about what is
        # **in** the classroom, and it is the question a student asks
        # when a teacher has posted something.  The words are the same
        # ones the WhatsApp list has, because the question is the same
        # question about a different box.
        "new", "latest", "update", "updates",
    ),
}

#: The names those services go by.
SERVICE_NAMES: tuple[str, ...] = (
    "whatsapp", "zoom", "classroom", "google classroom", "google drive",
)

#: The ways a student asks about the messages on their own phone
#: without saying "WhatsApp".  There is no other inbox in this
#: application, so "any new messages?", "what is in my inbox?" and "do
#: I have unread messages?" are questions about the linked phone -- and
#: the groups of their own university are what answers them.
OWN_MESSAGE_PHRASES: tuple[str, ...] = (
    "my message", "my messages", "my chat", "my chats", "my inbox",
    "unread message", "unread messages", "unread chat", "unread chats",
    "new message", "new messages", "any message", "any messages",
    "latest message", "latest messages", "last message", "last messages",
    "recent message", "recent messages",
    "in the inbox", "inbox",
    "message in the group", "messages in the group",
    "message in the chat", "messages in the chat",
)

#: The one exception: a message that comes **from the university** is
#: the university's communication and not the student's phone, and it
#: is answered from the university's own documents.
MESSAGE_FROM_THE_UNIVERSITY: tuple[str, ...] = (
    "from the university", "from university", "by the university",
    "the university send", "the university sends",
)


def _asks_about_a_service(question: str) -> bool:
    """Is this a question about what is in one of the student's services?

    The service has to be named **and** the question has to be about its
    contents.  "What is the latest on WhatsApp?" is about the contents;
    "what are WhatsApp's new features?" is about the product, and that
    is the world's to answer.

    The one exception is a group.  The groups the assistant can read are
    WhatsApp groups -- there is no other group service -- so a question
    about a group and what was said in it is a question about the
    student's own phone even when it does not say "WhatsApp": "any new
    message in the CSE group?" was answered with the Canadian
    Securities Exchange, because "CSE" was read as a company and the
    question went to the web.
    """

    lowered = (question or "").lower()
    words = set(re.findall(r"[a-z]+", lowered))
    if "group" in words and words & {
        "message", "messages", "update", "updates", "latest", "new",
        "said", "say", "says", "post", "posted", "chat", "tell", "told",
    }:
        return True
    # The student's own messages.  A question about messages, chats or
    # the inbox is a question about the phone, because there is no
    # other inbox here -- and the phone is where their groups are.
    # "Any new messages?" was answered from the web while the messages
    # of their own groups sat in the record.
    if any(phrase in lowered for phrase in OWN_MESSAGE_PHRASES):
        if not any(phrase in lowered for phrase in MESSAGE_FROM_THE_UNIVERSITY):
            return True
    for service, contents in SERVICE_CONTENTS.items():
        names = [name for name in SERVICE_NAMES if service in name]
        if not any(name in lowered for name in names):
            continue
        if words & set(contents):
            return True
        if any(phrase in lowered for phrase in ("what's new", "whats new", "what is new")):
            return True
    return False


def _file_passages(
    media: list[dict[str, Any]], question: str, *, budget: int = 9000, size: int = 1500
) -> list[str]:
    """The WhatsApp files that fit the question, with their provenance.

    Every selected passage keeps the file name and the sender, group and
    sent time of the WhatsApp message it came with.  The whole of every
    file does not fit a prompt, so files are cut into overlapping pieces
    and the best-matching pieces are kept.
    """

    words = {
        word for word in re.findall(r"[\w\u0980-\u09FF]+", (question or "").lower()) if len(word) > 2
    }
    files: dict[str, dict[str, Any]] = {}
    for item in media:
        if item.get("name"):
            files[str(item["name"])] = item
    lines: list[str] = []
    pieces: list[tuple[int, int, int, str, dict[str, Any], str]] = []
    for order, (name, item) in enumerate(files.items()):
        note = str(item.get("note") or "")
        lines.append(
            f"File: {name}"
            + (f" -- {note}" if note else "")
            + f" | Sent from: {item.get('from') or 'unknown'}"
            + f" | Group: {item.get('group') or 'unknown'}"
            + f" | Sent at: {item.get('timestamp') or 'unknown'}"
            + f" | Source: {item.get('kind') or 'WhatsApp file'}"
        )
        text = str(item.get("text") or "")
        for start in range(0, len(text), size - 300):
            piece = text[start:start + size]
            found = f"{name} {piece}".lower()
            score = sum(1 for word in words if word in found)
            pieces.append(
                (
                    -score,
                    start if not score else 0,
                    order,
                    name,
                    item,
                    piece,
                )
            )
            if start + size >= len(text):
                break
    used = 0
    for _score, _start, _order, name, item, piece in sorted(pieces, key=lambda p: p[:3]):
        if used + len(piece) > budget:
            continue
        used += len(piece)
        lines.append(
            f"From {name}:\n"
            f"Sent from: {item.get('from') or 'unknown'} | "
            f"Group: {item.get('group') or 'unknown'} | "
            f"Sent at: {item.get('timestamp') or 'unknown'} | "
            f"Source: {item.get('kind') or 'WhatsApp file'}\n"
            f"{piece}"
        )
    return lines


def _is_personal(question: str) -> bool:
    """Is this a question about the student, rather than about the university?

    The order of the tests is the point:

    1. A phrase that names the student's own record -- "my attendance" --
       is personal whatever else the question says.
    2. "What is the ..." is the university's.  So is a question that
       names a rule, a policy or a regulation.
    3. So is a question about one of the university's **programmes**:
       "the fees for MSc" is what the university charges, and the fee
       table is a university document.
    4. Otherwise a first-person word means a personal question: "how
       much have I missed?", "do I have classes today?"
    5. Otherwise a short question about a topic is personal: "attendance?"
       on its own is a student asking about their own attendance.
    6. Otherwise it is a university question, and the corpus answers it.
    """

    lowered = (question or "").lower()
    words = {word.strip(".,?!:;\"'()[]") for word in lowered.split() if word}

    if any(phrase in lowered for phrase in PERSONAL_RECORD_PHRASES):
        return True

    # A question about what is **in** one of the student's own services
    # is a question about the student.  It comes before the university's
    # framing, because "what is the latest on WhatsApp?" is framed like
    # a question about the university -- "what is the ..." -- and is not
    # one: it is about the student's phone, and the web answered it with
    # the news from Meta's blog.
    if _asks_about_a_service(question):
        return True

    # A class link is the student's own: it came to them in a message
    # from their teacher, and no university publishes one.  So a
    # question about one is a question about the student however long it
    # is -- the length rule below is about a subject the university
    # publishes, and this is not one.
    if "classlinks" in detect_topics(question):
        return True

    if any(lowered.startswith(frame) or f" {frame}" in lowered for frame in UNIVERSITY_FRAMING):
        return False

    if words & POLICY_WORDS:
        return False

    if _asks_about_a_programme(question):
        return False

    # A request is not a possessive.  "Can you please tell me about the
    # scholarship?" asks the assistant to say something about the
    # university's scholarship scheme; the "me" is the request, and the
    # student's own record holds no scholarship scheme at all.
    #
    # A request next to a word of ownership is still personal: "show me
    # my results" is the student's results, and the record is the only
    # thing that holds them.
    if any(phrase in lowered for phrase in _REQUEST_PHRASES):
        if not _has_ownership(lowered):
            # A request for a **schedule** is a request for the student's
            # own schedule.  "Give me the exam routine" names no
            # programme and no course, and the routine in the corpus is
            # their own programme's -- the answer has to be their rows
            # and not the hundred other rows of the same table.
            if not _asks_for_a_schedule(lowered):
                return False

    personal_words = (
        "my", "mine", "myself", "amar", "amr", "amader",
        # The same words in Bangla.  A student who writes "আমার ফলাফল"
        # is asking about their own results, and the corpus's answer --
        # "results are published after the semester ends" -- is not it.
        "আমার", "আমি", "আমাকে", "আমাদের", "আমার", "আমাদের",
    )
    if words & set(personal_words):
        return True

    # "I" and "me" are pronouns before they are possessives.  "Write me
    # a poem about the rain" is not a question about the student's
    # record, and it was answered with the record's refusal -- "I could
    # not find that in your own record" -- which is a true sentence
    # about a poem.
    if words & {"i", "me"}:
        if scope.is_off_topic(question):
            return False
        return True

    # The word that names a kind of schedule and nothing else -- "theory",
    # "lab" -- is the student asking for their own examination.  The
    # schedules in the corpus are one per programme, and the row that
    # belongs to the student is the one the register says is theirs.
    if loose_kind(question):
        return True

    # A bare topic -- "attendance?", "my dues", "cgpa" -- is a student
    # asking about themselves.  A long question about a topic is a
    # question about the university, and the corpus is the right place
    # to look.
    topics = detect_topics(question)
    if topics and len(words) <= 4:
        if bilingual.is_bangla_question(question) or bilingual.is_banglish_question(question):
            # In Bangla the word count misfires.  A whole sentence can
            # be four words long, and "পরীক্ষার ফি কত টাকা?" -- "how
            # much is the exam fee?" -- is a question about the
            # university, not about the student.  So in Bangla the rule
            # is the accurate one:
            #
            #   * a subject that exists only for one student is the
            #     student's, whether it says "my" or not;
            #   * a subject the university publishes is the university's,
            #     unless the question says "my" -- and the first-person
            #     rule above has already caught that;
            #   * a bare topic -- "উপস্থিতি", "সিজিপিএ" -- is the
            #     student asking about themselves.
            if set(topics) & _STUDENT_ONLY_TOPICS:
                return True
            if _has_question_word(question):
                return False
            return _bare_topic(question, topics)
        return True

    return False


class PersonalResolver:
    """Collects the personal evidence for a question."""

    def __init__(
        self,
        *,
        account_store: Any,
        user: Any,
        settings: Any = None,
        fetch_sims: Callable[[Any], Any] | None = None,
        whatsapp_link: Any = None,
    ) -> None:
        self.store = account_store
        self.user = user
        self.settings = settings
        #: Overridable so that the tests can answer without a network.
        self.fetch_sims = fetch_sims or self._fetch_sims
        #: The link to the student's own phone.  It is optional: a service
        #: with no bridge installed still answers, and the messages the
        #: refresher kept are used instead.
        self.whatsapp_link = whatsapp_link
        self._cache: dict[str, dict[str, Any]] = {}
        #: The live readings of this request, one per source.  A question
        #: that needs the classroom and the calendar is one answer, and
        #: Google is asked once each -- not once for the matching and
        #: again for the reading.
        self._live: dict[str, dict[str, Any] | None] = {}
        #: Sources whose question-time refresh already failed or was
        #: throttled; do not make an independent second request below.
        self._skip_live_refresh: set[str] = set()
        #: The question being answered, so that a reading can be
        #: narrowed by it.
        self._question = ""
        #: What the reading could not do, in the reader's own words.  It
        #: is handed to the context, which is what the answer is written
        #: from.  The line that says *why* a read failed used to raise
        #: an AttributeError, and the student was shown the crash
        #: instead of the reason.
        self._notes: list[str] = []

    def _take_notes(self) -> str:
        """The notes this reading made, and a clear hand of them over."""

        if not self._notes:
            return ""
        note = " ".join(self._notes).strip()
        self._notes.clear()
        return note

    # -- the connectors -------------------------------------------------

    def _sims_base_url(self) -> str:
        """Where SIMS is.

        The address is a setting, so a deployment that keeps its student
        record somewhere else can say so.
        """

        given = str(getattr(self.settings, "sims_base_url", "") or "")
        return given or sims_api.DEFAULT_BASE_URL

    def _fetch_sims(self, credentials: dict[str, Any]) -> dict[str, Any]:
        """Read the student's SIMS record."""

        session = sims_api.SimsSession(
            username=credentials.get("account", ""),
            base_url=self._sims_base_url(),
        )
        session.login(credentials.get("secret", ""))
        session.read()
        payload = session.to_dict()
        payload["errors"] = session.page_errors()
        return payload

    def _google_connections(self) -> list[tuple[str, dict[str, Any]]]:
        """Every Google connection of this account, the first one first.

        A student can have more than one Google account: the course
        account of their own and the account of a group they sit in.
        Both are classrooms worth answering from, and a session belongs
        to the account that made it -- so each one is read on its own
        and the courses are put together afterwards.
        """

        rows: list[tuple[str, dict[str, Any]]] = []
        for slot in self.store.connector_slots(self.user, "google"):
            data = self.store.connector_for(self.user, slot)
            if data:
                rows.append((slot, data))
        return rows

    def _google_tokens(self, slot: str = "google") -> google_api.GoogleTokens | None:
        credentials = self.store.connector_for(self.user, slot)
        if not credentials:
            return None
        extra = credentials.get("extra") or {}
        tokens = google_api.GoogleTokens.from_dict(extra.get("tokens", {}))
        if not tokens.access_token:
            return None
        return tokens

    def _google_blob(self, slot: str = "google") -> dict[str, Any]:
        """The encrypted blob the Google connector keeps.

        It holds the session -- the cookies Google gave back -- and,
        since the connector was last changed, the password beside it.
        The blob is decrypted by the account store; nothing here ever
        sees it in the clear.

        ``slot`` says **which** Google account the blob belongs to.  A
        student can have more than one, and a session belongs to the
        account that made it.
        """

        credentials = self.store.connector_for(self.user, slot)
        if not credentials:
            return {}
        blob = credentials.get("secret") or ""
        if not blob:
            return {}
        try:
            data = json.loads(blob)
        except (ValueError, TypeError):
            return {}
        return data if isinstance(data, dict) else {}

    def _google_session(
        self, slot: str = "google"
    ) -> google_session_api.GoogleSession | None:
        """The Google session, when the student signed in with a password.

        A session is kept where a password would have been: in the
        encrypted column of the connector.  What is in it is the
        cookie Google gave back, and the password that earned it, and
        neither is ever written down in the clear.
        """

        data = self._google_blob(slot)
        if not data.get("cookies"):
            return None
        return google_session_api.GoogleSession.from_dict(data)

    def _google_password(self, slot: str = "google") -> str:
        """The student's Google password, when the store keeps it.

        Google asks for the password again every so often -- the
        session it hands out is a session, and Google checks it -- and
        the reading answers that question from here, rather than
        sending the student to the panel to type it again.  A connector
        made before this was kept has no password in it, and then the
        student is asked, which is the honest thing to do.
        """

        return str(self._google_blob(slot).get("password") or "")

    def _keep_google_session(self, session: Any, slot: str = "google") -> None:
        """Write the session back after a reading.

        Google's own journey hands out new cookies as it goes, and a
        session that is written down once and never again is a session
        that goes stale.  The cookies that are alive after the reading
        are the ones that are kept -- with the password still beside
        them, so the next reading can repair the session too.

        The session goes back to the account it belongs to: a student
        can have more than one Google account, and the cookies of one
        are not the cookies of another.
        """

        try:
            credentials = self.store.connector_for(self.user, slot) or {}
            data = self._google_blob(slot)
            if not data:
                return
            data["cookies"] = list(getattr(session, "cookies", []) or [])
            data["signed_in"] = True
            self.store.connect(
                self.user,
                slot,
                secret=json.dumps(data),
                account=credentials.get("account", ""),
                extra=credentials.get("extra") or {},
            )
        except Exception:  # noqa: BLE001 - a session that cannot be written is still usable
            pass

    def _google_connected(self) -> bool:
        """Is Google connected at all, by either of the two ways?"""

        if self._google_access_token():
            return True
        session = self._google_session()
        return bool(session and session.signed_in)

    def _google_state(self) -> str:
        """Which of Google's four states this account is in.

        * ``oauth``   -- there is an access token;
        * ``session`` -- there is a password session with cookies in it;
        * ``linked``  -- the connector is there, but the session it keeps
          is empty, so the session has to be made again;
        * ``none``    -- Google was never connected.

        The panel and the answer both ask this question, and they have to
        give the same answer.  A panel that says "connected" while the
        answer says "not connected" leaves the student with two truths
        and no way of telling which one is real.

        **Every Google account of this student is looked at.**  A student
        can connect two of them -- the course Gmail of their own and the
        Gmail of a group they sit in -- and each one is stored under its
        own slot.  The state used to be read from the first slot alone,
        so a student who had connected a second Google account was told
        "Google Classroom is not connected" while the classroom sat there
        readable.  The best state of any slot is the state of the account:
        the strongest one that says it is usable wins.
        """

        states: list[str] = []
        for slot in self.store.connector_slots(self.user, "google"):
            data = self.store.connector_for(self.user, slot)
            if not data:
                continue
            if self._google_tokens(slot):
                states.append("oauth")
                continue
            blob = self._google_blob(slot)
            if blob.get("cookies"):
                session = google_session_api.GoogleSession.from_dict(blob)
                if session.signed_in:
                    states.append("session")
                    continue
            states.append("linked")
        if not states:
            return "none"
        for wanted in ("oauth", "session", "linked"):
            if wanted in states:
                return wanted
        return "none"

    def _google_access_token(self, slot: str = "google") -> str:
        tokens = self._google_tokens(slot)
        if tokens is None:
            return ""
        credentials = self.store.connector_for(self.user, slot) or {}
        extra = credentials.get("extra") or {}
        client_id = extra.get("client_id", "")
        client_secret = extra.get("client_secret", "")
        import time

        if tokens.expires_at and tokens.expires_at > time.time() + 60:
            return tokens.access_token
        try:
            refreshed = google_api.refresh_tokens(
                tokens, client_id=client_id, client_secret=client_secret
            )
        except google_api.GoogleError:
            return ""
        # The token goes back to the account it came from: a student can
        # have more than one Google account, and the token of one is not
        # the token of another.
        self.store.connect(
            self.user,
            slot,
            secret="",
            account=credentials.get("account", ""),
            extra={**extra, "tokens": refreshed.to_dict()},
        )
        return refreshed.access_token

    def _zoom_credentials(self) -> zoom_api.ZoomCredentials:
        credentials = self.store.connector_for(self.user, "zoom")
        extra = (credentials or {}).get("extra") or {}
        return zoom_api.ZoomCredentials(
            access_token=extra.get("access_token", ""),
            account_id=extra.get("account_id", ""),
            client_id=extra.get("client_id", ""),
            client_secret=extra.get("client_secret", ""),
        )

    # -- collection ------------------------------------------------------

    def collect(
        self,
        question: str,
        history: list[str] | None = None,
        *,
        skip_live_refresh: set[str] | None = None,
    ) -> PersonalContext:
        """The personal evidence for a question.

        ``history`` is the student's earlier questions in this chat.  A
        follow-up with no subject of its own -- "what are mine?" -- takes
        the subject of the question before it.
        """

        context = PersonalContext()
        # Another student's records are never read through this account.
        if scope.asks_for_another_students_private_record(question):
            return context
        if self.user is None:
            return context
        self._skip_live_refresh = set(skip_live_refresh or ())
        # The question itself is kept, because a reading may be narrowed
        # by it: a question that names a course is answered out of that
        # course, and a reading of every course of the student is a
        # reading of a good many seconds more.
        self._question = question
        # Whether the question is about the student is decided before
        # anything is fetched, and it is kept even when the record turns
        # out to be empty -- an empty record and a university question
        # need different answers.
        context.personal_question = _is_personal(question)
        # The student's own id, when the account's address carries it.
        # A marks sheet holds a row for every student of the class, and
        # this is what says which of those rows is the student's.
        context.student_id = _student_id_of(getattr(self.user, "email", ""))
        topics = detect_topics(question)
        if not topics and history and _is_personal(question):
            for earlier in reversed(history[-3:]):
                topics = detect_topics(earlier)
                if topics:
                    break

        # A fragment that continues the conversation is about what the
        # conversation was about.  "only 18" is the student narrowing
        # the schedule they were just shown to one day, and the answer
        # is **their** rows on that day -- so the register is read, and
        # the rows are marked.
        if not context.personal_question and history and _is_fragment(question):
            for earlier in reversed(list(history[-3:])):
                if not _is_personal(earlier):
                    continue
                earlier_topics = detect_topics(earlier)
                if set(earlier_topics) & {"exam", "schedule", "courses"}:
                    context.personal_question = True
                    topics = topics or earlier_topics
                    break
        # A question that **matches** one of the student's own things is a
        # question about the student, whatever else it says.  "Did they
        # post the lab manual?" names neither WhatsApp nor a message, and
        # the answer is one message in one group from three days ago.
        #
        # The record is on this machine, so this costs a read and no
        # network call, and the match is strict: a thing has to hold
        # **half** of the question's words and at least two of them.  A
        # question the corpus answers well must not be answered from a
        # coincidence in a group chat.
        matched = self._matched_topics(question)
        if matched:
            context.personal_question = True
            topics = list(topics) + [topic for topic in matched if topic not in topics]

        context.topics = topics
        # Whether the question is about something only the record holds.
        # "How much is my semester fee due?" does; "What do I need to
        # bring to admission?" does not, even though it says "I".
        context.personal_record_question = context.personal_question and bool(
            set(topics) & RECORD_TOPICS
        )
        # A question about the contents of one of the student's own
        # services.  The university's own documents do not hold them, so
        # the corpus is not offered for such a question.
        context.service_question = _asks_about_a_service(question)
        # The decision is made once, here, and it is the same decision
        # for every connector: a question about the university's rules is
        # never answered from the student's own account.  Without this
        # the topic words alone would be enough to send a fetch to
        # SIMS for "what is the attendance policy?".
        #
        # The decision is the one that was made above -- ``context
        # .personal_question`` -- and not a second reading of the
        # question: a fragment that continues the conversation was made
        # personal there, and reading the question again here undid it.
        if not context.personal_question:
            return context

        labels = 0

        def add(title: str, text: str, origin: str, locator: str = "") -> None:
            nonlocal labels
            if not text.strip():
                return
            labels += 1
            context.sources.append(
                PersonalSource(
                    label=f"P{labels}",
                    title=title,
                    text=text.strip(),
                    origin=origin,
                    account=self.user.email,
                    locator=locator or title,
                )
            )

        if "whatsapp" in topics:
            self._collect_whatsapp(context, add, topics, question)
        if "classlinks" in topics:
            self._collect_class_links(context, add)
        if any(topic in topics for topic in ("attendance", "results", "schedule", "courses", "exam", "fees")):
            self._collect_sims(context, add, topics, question)
        if "coursework" in topics:
            self._collect_classroom(context, add)
        if "calendar" in topics or "zoom" in topics:
            self._collect_calendar(context, add, topics)
        if "zoom" in topics:
            self._collect_zoom(context, add)

        # The pages of the open web that PUPA looked up for this kind of
        # question before.  They are not the record: a page from the open
        # web is somebody else's words, and they are handed over apart
        # from the record's own passages so that they keep their label.
        context.web_notes = self._web_notes(question)

        # A record question the record cannot answer is still answered.
        # The passage says what was looked for, what was not there and
        # what the record does hold: a student who asked "what have I
        # missed?" is told that SIMS has no attendance page and that
        # Google Classroom is not connected -- both of which they can
        # act on -- rather than being given a bare "not in your record".
        #
        # Only the subjects the record alone can answer are treated this
        # way.  A question the university's own documents can answer is
        # still answered from them: the note about a missing page must
        # not take a question away from the corpus.
        #
        # And the note is for a record that **was** read and did not have
        # the page.  A record that is not connected at all is left to the
        # note it already writes -- "SIMS is not connected for this
        # account" is the whole answer for an account that has not
        # connected SIMS -- while a record that is connected and has no
        # attendance page needs the passage, because the model reads the
        # passages and not the notes.
        if (
            context.personal_record_question
            and context.notes
            and not any("SIMS is not connected" in note for note in context.notes)
            and {"attendance", "coursework", "calendar"} & set(topics)
        ):
            add(
                "What your record could not say",
                "What your record could not say\n" + "\n".join(context.notes),
                "SIMS",
                "your record",
            )

        return context

    def _results_passage(
        self,
        facts: list[Any],
        question: str = "",
        register: list[Any] | None = None,
    ) -> str:
        """The student's own results, one line per course.

        When the question names a course, only that course's line is
        shown.  The record holds forty-four of them -- every course of
        every semester -- and a student asking "what grade did I get in
        cse322" was refused while the answer sat in the middle of the
        pile.  The smaller the passage, the smaller the chance of the
        answer being missed.

        The course code is matched without regard to case, because a
        student typing on a phone writes "cse322" as often as "CSE322".
        """

        wanted = _course_codes_in(question)
        if not wanted:
            # "my marks 403" is "my CSE403 marks" with the letters left
            # off.
            wanted = self._the_course_of_a_bare_number(question, facts, register)
        if not wanted:
            return sims_api.facts_to_passage(
                facts, heading="Your SIMS record -- results"
            )

        lines = ["Your SIMS record -- results"]
        shown = 0
        rows: list[list[str]] = []
        for fact in facts:
            label = str(getattr(fact, "label", "") or "")
            if not label:
                continue
            if not any(code in label.upper() for code in wanted):
                continue
            rows.append(_result_row_cells(label))
            shown += 1
        if not shown:
            # The code the student wrote is not the code the record
            # holds, but it is **one letter** out of it -- "my CSC 403
            # result" is "my CSE403 result" typed on a phone keyboard.
            # So the record's own code is looked for, and the row that
            # holds it is shown.
            near: set[str] = set()
            for fact in facts:
                label = str(getattr(fact, "label", "") or "")
                if not label:
                    continue
                for code in _codes_in_text(label):
                    if any(_one_character_out(written, code) for written in wanted):
                        near.add(code)
            for fact in facts:
                label = str(getattr(fact, "label", "") or "")
                if not label:
                    continue
                if not any(code in label.upper() for code in near):
                    continue
                rows.append(_result_row_cells(label))
                shown += 1
        if shown:
            # **The rows are a table, and a table is the shape the
            # student reads.**  Forty-four rows of "Course: CSE107;
            # Title: ...; Grade: A" arrived as one passage, and the
            # model crammed them into a single sentence -- the student
            # saw a wall of text with no breaks.  A table with the real
            # column headings the record uses is what the record
            # actually is, and the model copies the shape it is given.
            lines.append(_result_table(rows))
        else:
            # The course the student wrote may be **on the register**
            # and hold no result: a course of the running semester has
            # no grade yet, and the student asking "my CSE403 result"
            # wants to know that -- not to be told about a course they
            # have never taken.
            courses = _parse_register(list(register or []))
            near = [
                course
                for course in courses
                if course.code
                and any(
                    written == course.code
                    or _one_character_out(written, course.code)
                    for written in wanted
                )
            ]
            if near:
                course = near[0]
                # The wording says **where** the grade is missing.  "Your
                # record holds no result" reads as "you have no mark", and
                # a student whose teacher has sent them a marks sheet with
                # the mark in it is not to be told that they have none.
                # The wording says where the grade is **not** and why.
                # "Your SIMS transcript holds no grade for CSE403" reads as
                # the answer to a question about the student's mark -- and
                # the model believed it: it was shown the student's own
                # row with the mark in it and still said the sources did
                # not answer. So the sentence says **yet**, and says why:
                # a course of the running semester has its marks given in
                # a sheet before they are entered in the transcript.
                lines.append(
                    f"Your SIMS transcript holds no grade for {course.code} yet."
                )
                if course.semester:
                    lines.append(
                        f"The register shows {course.code} for {course.semester} "
                        f"-- a course of the running semester, whose marks are "
                        f"usually given in a sheet before they are entered in "
                        f"the transcript."
                    )
            else:
                # No row for that course: say so rather than handing
                # over somebody else's results.
                lines.append(
                    "Your record holds no result for "
                    + ", ".join(sorted(wanted))
                    + "."
                )
        return "\n".join(lines)

    def _the_course_of_a_bare_number(
        self,
        question: str,
        facts: list[Any],
        register: list[Any] | None,
    ) -> set[str]:
        """The course a question names by its number alone.

        "my marks 403" is "my CSE403 marks" with the letters left off,
        the way a student types on a phone.  The number is matched
        against the codes the **record** holds, so a number that is not
        a course matches nothing here.

        When several of the record's courses end with the number, the
        one of the **running semester** wins: a student asking "my
        marks 403" means the course they are sitting in now, not the one
        they took last year.  When even that does not tell them apart,
        nothing is narrowed: the whole transcript is better than the
        wrong course.
        """

        codes: dict[str, str] = {}
        for fact in facts:
            label = str(getattr(fact, "label", "") or "")
            for code in _codes_in_text(label):
                codes.setdefault(code, "")
        for course in _parse_register(list(register or [])):
            if course.code:
                codes.setdefault(course.code, course.semester or "")
        code = the_course_of_a_bare_number(question, codes.items())
        return {code} if code else set()

    def _schedule_passage(
        self, rows: list[Any], facts: list[Any], question: str = ""
    ) -> str:
        """The student's own class schedule, one line per class.

        The raw rows are "Course: CSE403; Section: 17; Day: Friday;
        Start: 15:50:00; End: 17:30:00; Room: 219".  A model handed
        that copies it out, and a student reading the copy learns
        nothing they could not have read off the page themselves.  One
        line per class -- "CSE403, section 17, Friday 15:50-17:30,
        Room 219" -- is evidence the model has to turn into an answer.

        **When the question names a course, only that course's row is
        shown.**  The student asked "which room is my CSE402 class in?"
        and the record lists five classes; three of them are in room 219
        and CSE402's own row has no room at all.  Shown all five, the
        model answered "701" -- another course's room, handed to the
        student as their own.  Shown only CSE402's row, the answer has
        to come from that row or from nowhere.

        And the row that *is* shown says what it does not have: a class
        with no room in the record is a class the record does not say
        the room of.  That is the difference between "room 219" and the
        truth, and it has to be in the evidence for the model to be
        able to tell them apart.
        """

        lines = ["Your SIMS record -- schedule"]

        # Today's date, because "when is my next class?" and "how many
        # classes do I have on Monday?" are questions about *when*, and
        # the record lists the days a class meets without saying which
        # day it is today.  Without the date the assistant cannot tell
        # the next class from the one after it, and it refused a
        # question its own timetable answers.
        today = datetime.date.today()
        lines.append(
            f"Today is {today.strftime('%A %d %B %Y')}."
        )

        wanted = _course_codes_in(question)
        shown = rows
        if wanted:
            focused = [row for row in rows if str(getattr(row, "code", "")).upper() in wanted]
            if focused:
                shown = focused

        for row in shown:
            lines.append(row.summary())

        if wanted and shown:
            # Say what the row does not carry.  A missing field is a
            # fact about the record, and the model cannot report it if
            # the record never says the field is missing.
            missing = _missing_fields(question, shown)
            if missing:
                lines.append(
                    "Note: the record does not give the "
                    + ", ".join(missing)
                    + " for "
                    + ", ".join(sorted(wanted))
                    + ". Do not take it from another course's row."
                )
        elif not rows:
            # Nothing parsed as a class: keep the page as it is rather
            # than losing it.
            for fact in facts:
                label = str(getattr(fact, "label", "") or "").strip()
                if label:
                    lines.append(label)
        return "\n".join(lines)

    def _collect_sims(
        self,
        context: PersonalContext,
        add: Callable[..., None],
        topics: list[str],
        question: str = "",
    ) -> None:
        credentials = self.store.connector_for(self.user, "sims")
        if not credentials or not credentials.get("secret"):
            context.notes.append(
                "SIMS is not connected for this account, so your own record could "
                "not be read."
            )
            return
        try:
            payload = self._live_record("sims")
        except Exception as error:  # noqa: BLE001 - reported to the student
            context.notes.append(f"Your SIMS record could not be read: {error}")
            return
        # **What went wrong is said, in the reader's own words.**  The
        # reason travels with the reading, and the reading is what the
        # answer is written from -- so the answer says "the sign-in
        # failed" when the sign-in failed, and "no attendance page was
        # found" when there was no attendance page.
        reason = ""
        if isinstance(payload, dict) and payload.get("_error"):
            reason = str(payload.get("_error") or "")
            payload = None
        if not payload:
            payload = self._cached_record("sims", max_age=None) or {}
            if payload:
                context.notes.append(
                    "Your SIMS record could not be read just now"
                    + (f" ({reason})" if reason else "")
                    + ", so what follows is an older reading of it."
                )
            elif reason:
                context.notes.append(reason)
                return
        facts = [sims_api.Fact(**item) for item in payload.get("facts", [])]
        if not facts:
            detail = "; ".join(payload.get("errors") or [])
            menu = "; ".join((payload.get("links") or [])[:12])
            context.notes.append(
                (reason or "SIMS signed in, but no record could be read from it.")
                + (f" Details: {detail}" if detail else "")
                + (f" Links found on your SIMS page: {menu}" if menu else "")
            )
            # Do not cache an empty read: the next question should try again.
            try:
                self.store.set_record(self.user, "sims", {})
            except Exception:  # noqa: BLE001
                pass
            self._cache.pop(f"sims:{credentials.get('account', '')}", None)
            return
        grouped = sims_api.group_facts(facts)

        # Which SIMS pages answer which subject.  A CGPA is printed on
        # the profile page, so "results" falls back to it; registered
        # courses are on the schedule page.
        fallbacks = {
            "results": ("results", "profile"),
            "courses": ("courses", "schedule", "profile"),
            "fees": ("fees", "profile"),
        }
        sims_topics = ("attendance", "results", "schedule", "courses", "exam", "fees")
        wanted: list[str] = []
        for topic in topics:
            if topic not in sims_topics:
                continue
            for section in fallbacks.get(topic, (topic,)):
                if section not in wanted:
                    wanted.append(section)

        # "What are my completed courses?" is a question about the courses
        # that are finished, and the registered list -- the ones being
        # taken right now -- is a different answer to a different
        # question.  So when the student says "completed", the registered
        # list is left out.
        if _mentions_completed(question) and "courses" in wanted:
            wanted.remove("courses")

        # The registered list is also what an exam or a timetable is
        # checked against.  "When is my exam?" is answered by a row of a
        # schedule document, and the row is the student's own only if the
        # register says the student is in that section of that course --
        # so the register is read whenever the question is about either.
        if (
            not _mentions_completed(question)
            and any(topic in topics for topic in ("exam", "schedule"))
            and "courses" not in wanted
            and "courses" in grouped
        ):
            wanted.append("courses")

        # Say plainly which page could not be read, instead of handing
        # the student some other page's contents as if it were the answer.
        page_errors = {
            page.get("key"): page.get("error")
            for page in payload.get("pages", [])
            if page.get("error")
        }
        for topic in topics:
            if topic in sims_topics and not any(
                section in grouped for section in fallbacks.get(topic, (topic,))
            ):
                reason = page_errors.get(topic) or page_errors.get("schedule" if topic == "courses" else topic) or "nothing was found there"
                context.notes.append(
                    f"The {topic} page of your SIMS could not be read ({reason})."
                )
        available = [section for section in wanted if section in grouped]

        # Attendance is the one page this university does not publish
        # where the assistant can read it, so "what have I missed?" has
        # nothing to read and the answer was a bare "not in your record".
        #
        # The timetable is the other half of the answer: these are the
        # classes the absences would be counted against, and a student
        # who is told "your SIMS has no attendance page -- here is your
        # timetable" can go and check.  So the timetable is offered when
        # the attendance page is missing.
        attendance_missing = "attendance" in topics and "attendance" not in grouped
        if attendance_missing and "schedule" in grouped and "schedule" not in wanted:
            wanted.append("schedule")
            available = [section for section in wanted if section in grouped]

        if not available:
            menu = "; ".join((payload.get("links") or [])[:15])
            if menu:
                context.notes.append(f"Links found on your SIMS page: {menu}")
            return

        # The student's own class schedule, read as schedule rows.  It is
        # the other half of the cross-check: the register says which
        # sections are the student's, and this says when and where those
        # sections meet.
        schedule_rows: list[Any] = []
        if "schedule" in grouped:
            schedule_rows = _parse_schedule_rows(grouped["schedule"])

        for topic in available:
            section = grouped[topic]
            if topic == "schedule" and schedule_rows:
                text = self._schedule_passage(schedule_rows, section, question)
            elif topic == "results":
                text = self._results_passage(
                    section, question, grouped.get("courses") or []
                )
            else:
                text = sims_api.facts_to_passage(
                    section, heading=f"Your SIMS record -- {topic}"
                )
            if attendance_missing and topic == "schedule":
                # The passage has to say what is missing, because a note
                # outside the passage is not something the model reads.
                # "Your timetable" on its own reads as an answer to "what
                # have I missed?", and it is not one.
                text = (
                    "Your SIMS record has no attendance page (nothing was found "
                    "there), so the classes you missed cannot be read from it.\n\n"
                    + text
                )
            add(f"Your SIMS record: {topic}", text, "SIMS", f"SIMS {topic}")

        # The register, read out of the registered-courses rows: this is
        # what a schedule document is checked against.
        if "courses" in grouped:
            context.register = _parse_register(grouped["courses"])
            context.register_rows = [
                str(getattr(fact, "label", "") or "") for fact in grouped["courses"]
            ]
            # The register, said plainly.  "I dont have ENG 105" is a
            # question about one course, and answering it needs the
            # list to compare that course with: the courses the
            # student *does* have.  The rows of the page carry the
            # details of each course; this carries the list itself.
            codes = [course.code for course in context.register if course.code]
            if codes:
                text = (
                    "The courses on your register are: "
                    + ", ".join(codes)
                    + "."
                )
                # The course the question names, and whether it is on
                # that list.  This is a set membership test on the
                # record, and it is done here rather than left to the
                # model: "I dont have ENG 105" was answered "That is
                # correct" once and "I could not find that in your own
                # record" another time, and the record is the same
                # record both times.
                on_register = {code.upper() for code in codes}
                for code, written in _course_codes_as_written(question):
                    if code in on_register:
                        text += (
                            f" The question asks about {written}, and {written} IS on "
                            f"the register."
                        )
                        continue
                    # The code the student wrote is not on the register,
                    # but it is **one letter** out of a code that is:
                    # "my CSC 403 result" is "my CSE403 result" typed on
                    # a phone keyboard, and telling the student they do
                    # not have CSE403 is telling them something false.
                    near = [
                        other
                        for other in sorted(on_register)
                        if _one_character_out(code, other)
                    ]
                    if near:
                        text += (
                            f" The question asks about {written}, which is one letter "
                            f"out of {near[0]}; {near[0]} IS on the register."
                        )
                        continue
                    text += (
                        f" The question asks about {written}, and {written} is NOT "
                        f"on the register: the student does not have it."
                    )
                add(
                    "Your register",
                    text,
                    "SIMS",
                    "SIMS register",
                )

        # The fee statement's rows and the exam schedule's rows, kept raw.
        # A calculation reads numbers out of them: the amount due, the
        # date to count to.
        if "fees" in grouped:
            context.fee_rows = [
                str(getattr(fact, "label", "") or "") for fact in grouped["fees"]
            ]
        if "profile" in grouped:
            # The profile is printed as "Student ID:: CGPA: (...); 241000001:
            # 3.63 (Rumana Haque, ..., 13 credits, 110 credits)".
            # The numbers are in the part after the semicolon, and the
            # part before it is the heading -- so the heading is dropped
            # and the values kept.
            context.profile_values = [
                str(getattr(fact, "label", "") or "").rsplit(";", 1)[-1].strip()
                for fact in grouped["profile"]
            ]
        if "exam" in grouped:
            context.exam_rows = [
                str(getattr(fact, "label", "") or "") for fact in grouped["exam"]
            ]

        context.schedule_rows = schedule_rows

    def _matched_topics(self, question: str) -> list[str]:
        """The subjects the question **matches**, whatever it says.

        A question is matched against the contents of the student's own
        record: a message of a group they are in, an assignment of their
        coursework, a post their teacher made, an entry of their
        calendar.  "Did they post the lab manual?" names none of them,
        and the answer is one message in one group from three days ago.

        **The decision is cheap and the reading is live.**  The matching
        is a question about *what to pull*, and a pull of the classroom
        costs a browser a good many seconds.  So the kept copy is read
        to decide, and the source itself is read live afterwards --
        except where the reading is free: the phone is a file on this
        machine, and it is read as it is.

        The match is strict: a thing has to hold **half** of the
        question's words and at least two of them.  A question the
        corpus answers well must not be answered from a coincidence in a
        group chat.
        """

        if not question or not question.strip():
            return []
        topics: list[str] = []

        # The phone: a file on this machine, and it is read as it is.
        record = self._live_record("whatsapp") or {}
        messages = [
            message for message in (record.get("messages") or []) if isinstance(message, dict)
        ]
        if messages:
            groups = [
                group for group in (record.get("group_list") or []) if isinstance(group, dict)
            ]
            names = whatsapp_api.group_names(groups)
            texts = [
                (
                    f"{whatsapp_api.group_name(message, names)} "
                    f"{whatsapp_api.sender_name(message, '')} {message.get('text', '')}"
                )
                for message in messages
            ]
            if matching.matches_any(question, texts):
                topics.append("whatsapp")

        # The classroom: read live when the question names a course of
        # the student, because a course is what a post belongs to, and
        # a post that arrived an hour ago is a post the student can ask
        # about.  Otherwise the kept copy is enough to decide.
        record = self._classroom_for_matching(question)
        courses = record.get("courses") or []
        if courses:
            texts = []
            for course in courses:
                texts.append(str(course.get("name") or ""))
                for work in course.get("assignments") or []:
                    texts.append(
                        f"{work.get('title', '')} {work.get('description', '')}"
                    )
                # The posts of the course: the syllabus of an exam and
                # the topics it will be asked on live in the stream, and
                # a question about them names nothing else.
                for post in course.get("posts") or []:
                    if not isinstance(post, dict):
                        continue
                    texts.append(
                        f"{post.get('title', '')} {post.get('text', '')}"
                    )
            if matching.matches_any(question, texts):
                topics.append("coursework")

        record = self._cached_record("calendar", max_age=None) or {}
        events = record.get("events") or []
        if events:
            texts = [
                f"{event.get('summary', '')} {event.get('description', '')}"
                for event in events
                if isinstance(event, dict)
            ]
            if matching.matches_any(question, texts):
                topics.append("calendar")

        return topics

    def _classroom_for_matching(self, question: str) -> dict[str, Any]:
        """The classroom, as the matching wants to see it.

        A question that names a course of the student -- "CSE437 final
        exam syllabus" -- is a question about what that course's teacher
        has posted, and the post is read **now**: a teacher posts a
        notice and the student asks about it, and the kept copy of the
        classroom does not have the notice yet.

        A classroom that has never been read is read now as well: there
        is nothing to match against, and a question that matches
        nothing is a question that is answered from nothing.

        Any other question is matched against the kept copy, because
        the classroom is read in a browser and that is a good many
        seconds of waiting that a question about the university should
        not pay for.
        """

        kept = self._cached_record("classroom", max_age=None) or {}
        if _course_codes_in(question) or not kept.get("courses"):
            return self._live_record("classroom") or kept
        return kept

    def _cached_record(
        self, key: str, *, max_age: float | None = 300.0
    ) -> dict[str, Any] | None:
        """The stored record for this account, if it is still fresh.

        The record the refresher writes is what the answer is built
        from.  A record that has gone stale is not used: it is read
        again instead, because a mark entered in the office an hour ago
        is not the same as the one the student is asking about now.

        ``max_age`` of ``None`` asks for the stored copy whatever its
        age.  That is the **fallback** -- what an answer falls back to
        when the live reading fails.  A week-old answer that says it is
        a week old is better than no answer, and the student is told
        which one they are reading.
        """

        try:
            stored = self.store.get_record(self.user, key)
        except Exception:  # noqa: BLE001 - a record that cannot be read is simply not cached
            return None
        if not stored:
            return None
        if max_age is None:
            return stored
        fetched_at = float(stored.get("_fetched_at", 0) or 0)
        if fetched_at and (time.time() - fetched_at) < max_age:
            return stored
        return None

    # -- the live readings -----------------------------------------------

    def _live_record(self, key: str) -> dict[str, Any] | None:
        """Resolve one of the student's own sources with its freshness policy.

        The source-specific background worker may have read the source
        recently. A saved SIMS, Classroom or Calendar reading within that
        source's own freshness window is reused, avoiding a second sign-in
        and fetch for the same data. When the reading is too old, the
        question-time refresh can fetch it before the answer; if a read
        fails, the saved copy remains a fallback and is identified as old.
        The linked phone also has a fast local bridge path and webhook writes
        are recorded when delivered.

        **One read per source per request.** A question that needs Classroom
        and Calendar is one answer, and each Google source is resolved once.
        The same resolved reading is used for matching and answering, so a
        newly read post is not missed between those steps.
        """

        if key in self._live:
            return self._live[key]
        self._live[key] = None
        if key in self._skip_live_refresh:
            # The question-time refresh already tried or deliberately
            # skipped this source. Reuse its saved fallback rather than
            # bypassing the retry cadence with a second sign-in here.
            self._live[key] = self._cached_record(key, max_age=None)
            return self._live[key]
        # A record that was read **a moment ago** is not signed in for
        # again.  SIMS is a sign-in and seven page fetches, and a
        # question took twenty seconds to answer because the refresher
        # had read the record for it and the answer signed in a second
        # time to read the same pages -- and the next question a third
        # time.  So while the kept reading is fresh -- read within the
        # source's own interval, which is the refresher's clock -- it
        # is used as it stands, and the memo below is what makes the
        # rest of this request read it once.  A reading older than
        # that is not trusted: it is read live, as it always was.
        if key in ("sims", "classroom", "calendar"):
            fresh = self._cached_record(
                key,
                max_age=float(_SOURCE_INTERVALS.get(key, 300.0)),
            )
            if fresh:
                self._live[key] = fresh
                return fresh
        try:
            if key == "classroom":
                record = self._fetch_classroom_record()
            elif key == "calendar":
                record = self._live_calendar_record()
            elif key == "whatsapp":
                record = self._live_whatsapp_record()
            elif key == "sims":
                record = self._live_sims_record()
            else:
                record = None
        except Exception:  # noqa: BLE001 - a failed reading falls back to the stored copy
            record = None
        self._live[key] = record
        return record

    def _live_calendar_record(self) -> dict[str, Any] | None:
        """The calendar, read now.

        ``_fetch_calendar_record`` reads the events and keeps them; this
        wraps them in the shape the record has, so that the callers do
        not have to know which of the two they are holding.
        """

        events = self._fetch_calendar_record()
        if events is None:
            return None
        return {"events": events, "_fetched_at": time.time()}

    def _live_sims_record(self) -> dict[str, Any] | None:
        """The student's own SIMS record, read now.

        The record is the student's own marks and their own attendance,
        and they change while the student is asking about them.  So it
        is read for this question and not taken from the copy that is
        kept.
        """

        credentials = self.store.connector_for(self.user, "sims")
        if not credentials or not credentials.get("secret"):
            return None
        try:
            payload = self.fetch_sims(credentials)
        except Exception as error:  # noqa: BLE001 - reported to the student
            reason = f"Your SIMS record could not be read: {error}"
            self._notes.append(reason)
            # **The reason travels with the reading.**  It used to sit
            # in the notes, and the notes are shared: the next reading
            # that took them took the reason with them, and the student
            # was told "SIMS signed in, but no record could be read from
            # it" -- about a sign-in that never happened.
            return {"_error": reason}
        if not isinstance(payload, dict):
            return None
        payload["_fetched_at"] = time.time()
        try:
            self.store.set_record(self.user, "sims", payload)
        except Exception:  # noqa: BLE001 - a record that cannot be kept is still usable
            pass
        return payload

    def _the_phone_is_mine(self) -> bool:
        """Is the linked phone this account's own?

        The phone is recorded against the account that scanned the code.
        A resolver asked on behalf of another account must not read it:
        the messages on a phone are the messages of the person who owns
        it, and nobody else's.
        """

        owner = getattr(self.store, "phone_owner", None)
        if not callable(owner):
            return False
        try:
            the_owner = owner()
        except Exception:  # noqa: BLE001 - the record is optional
            return False
        if the_owner is None:
            return False
        return getattr(the_owner, "id", None) == getattr(self.user, "id", None)

    def _live_whatsapp_record(self) -> dict[str, Any] | None:
        """The phone, read now.

        The bridge writes what it receives to a file.  The file is read
        from the beginning -- so the messages are seen without being
        taken away from the refresher, which would leave the record
        empty for ever -- and the groups the phone is in are read with
        it, so that a message which carries only an identifier is shown
        with the name the student knows the group by.

        The files that came with the messages and the class links inside
        them are not re-read here: they were read when they arrived and
        they are kept, so the stored copy of them is the current one.
        """

        link = self.whatsapp_link
        if link is None:
            return None
        # The phone belongs to the account that linked it, and to no other
        # account: a phone is somebody's own, and the messages in it are
        # theirs.  Without this the phone was read for every account on
        # the machine, which is not a thing a student would want.
        if not self._the_phone_is_mine():
            return None
        try:
            messages = link.all_messages()
            groups = link.status().group_list
        except Exception:  # noqa: BLE001 - the phone is optional
            return None
        groups = [group for group in groups or [] if isinstance(group, dict)]
        names = whatsapp_api.group_names(groups)
        kept = whatsapp_api.normalise(messages, names)

        stored = self._cached_record("whatsapp", max_age=None) or {}
        # The messages that came through the webhook and the ones that
        # came through the phone are both the student's own, and a
        # message that arrived by one door is not repeated by the other.
        # So the two are put together, and a message is kept once.
        seen = {
            str(message.get("id") or "")
            for message in kept
            if str(message.get("id") or "")
        }
        for message in stored.get("messages") or []:
            if not isinstance(message, dict):
                continue
            identifier = str(message.get("id") or "")
            if identifier and identifier in seen:
                continue
            if identifier:
                seen.add(identifier)
            kept.append(
                {
                    "id": identifier,
                    # The name of the person who sent it, and the
                    # name of the group it was sent in.  An
                    # identifier is never a name.
                    "from": whatsapp_api.sender_name(message),
                    "sender_id": str(message.get("sender_id") or ""),
                    "group": whatsapp_api.group_name(message, names),
                    "group_id": str(message.get("group_id") or ""),
                    "text": str(message.get("text") or ""),
                    "timestamp": str(message.get("timestamp") or ""),
                    "kind": str(message.get("kind") or ""),
                }
            )
        whatsapp_api.fill_sender_names(kept)
        # The groups the phone is in, not only the ones that have said
        # something: a group the student is in and that has been quiet
        # is still one of their groups, and "which groups am I in?" has
        # to answer it.
        listed: list[str] = []
        for message in kept:
            group = str(message.get("group") or "")
            if group and group not in listed:
                listed.append(group)
        for group in groups:
            name = str(group.get("name") or "")
            if name and name not in listed:
                listed.append(name)

        record = {
            "messages": kept,
            "groups": listed,
            "group_list": groups,
            "media": list(stored.get("media") or []),
            "class_links": list(stored.get("class_links") or []),
            "_fetched_at": time.time(),
        }
        # The class links are found in the messages that are here, so a
        # link the teacher sent an hour ago is found again.
        links = []
        for message in kept:
            links.extend(class_links_api.links_in(message))
        record["class_links"] = class_links_api.keep(
            list(stored.get("class_links") or []), links
        )
        try:
            self.store.set_record(self.user, "whatsapp", record)
        except Exception:  # noqa: BLE001 - a record that cannot be kept is still usable
            pass
        return record

    def _live_or_stored(
        self, key: str, *, max_age: float | None = 300.0
    ) -> tuple[dict[str, Any] | None, bool]:
        """The record for a source: read now, and the kept one if it fails.

        The second value says whether the **kept** copy was used, so the
        student is told that what they are reading is an older reading
        and not a live one.
        """

        record = self._live_record(key)
        if record:
            return record, False
        return self._cached_record(key, max_age=max_age), True

    def _collect_classroom(self, context: PersonalContext, add: Callable[..., None]) -> None:
        """Collect coursework and posts under Classroom's freshness policy.

        A recent successful reading can be reused within its source window;
        an older one is fetched again when possible. If the fetch fails, the
        saved copy remains available and the answer is marked as older. The
        coursework is the list of assignments; the stream is what the teacher
        wrote, and a course's exam syllabus and suggested topics are in the
        stream and nowhere else. "CSE437 final exam syllabus" was answered
        with last term's exam schedule because the stream was never read --
        the question was about a post, and the reading was about a list.
        """

        record, older = self._live_or_stored("classroom", max_age=None)
        courses = (record or {}).get("courses")
        reason = self._take_notes()
        if not courses:
            # "Not connected", "connected but the session has to be made
            # again" and "connected but could not be read" are three
            # different problems, and only one of them is fixed by
            # connecting Google.  The student is told which one it is,
            # and the panel says the same thing.
            state = self._google_state()
            if state in ("oauth", "session"):
                problem = (
                    "Google Classroom is connected for this account, but your "
                    "coursework could not be read."
                    + (f" {reason}" if reason else "")
                )
            elif state == "linked":
                problem = (
                    "Google Classroom is connected for this account, but the "
                    "session it keeps has to be made again: press 'Sign in "
                    "again' on the Google card."
                    + (f" {reason}" if reason else "")
                )
            else:
                problem = (
                    "Google Classroom is not connected for this account, so your "
                    "assignments could not be read."
                )
            context.notes.append(problem)
            # The note is not something the model reads, so the fact is
            # also a passage: "what have I missed?" asks about the
            # assignments as well as the classes, and the answer has to
            # say that the assignment half could not be read and why.
            add(
                "Your Google Classroom",
                "Your Google Classroom\n"
                + problem
                + " There is nothing here to say about the ones you have "
                "missed.  Connecting Google Classroom brings the coursework "
                "into this assistant, and the question can then be answered "
                "from it.",
                "Google Classroom",
                "Google Classroom coursework",
            )
            return
        if older:
            context.notes.append(
                "Your Google Classroom could not be read just now, or came "
                "back thinner than the reading kept, so what follows is an "
                "older reading of it."
            )
        lines: list[str] = []
        for course in courses:
            lines.append(
                f"Course: {course.get('name', '')} "
                f"({course.get('section') or 'no section'})"
                f" -- teacher {course.get('teacher') or 'not given'}"
            )
            # The assignments come first, and the materials after them,
            # and each says what it is.
            #
            # The model put the lectures under "Assignments for course
            # ..." when the passage said "Material: ..." -- so the
            # material says plainly that it is not an assignment.  A
            # student told they have work to do that they do not have
            # is told something false.
            works = list(course.get("assignments") or [])
            for work in sorted(
                works, key=lambda one: 0 if is_assignment(one) else 1
            ):
                # The state is said in the words a person would use,
                # and when the classroom says nothing about it, that is
                # said as well.  A line with a gap in it is where the
                # model writes what it thinks is true: the state was
                # missing, and the answer said the work had not been
                # turned in.
                label = _WORK_LABELS.get(
                    str(work.get("type") or "").lower(), "Assignment"
                )
                if not is_assignment(work):
                    label = "Material (not an assignment, nothing to hand in)"
                    state = ""
                else:
                    state = f", {state_in_words(work)}"
                lines.append(
                    f"{label}: "
                    f"{work.get('title', '')} -- course "
                    f"{course.get('name', '')}, due {work.get('due') or 'no due date'}"
                    f"{state}"
                )
            # What the teacher posted in the course.  The syllabus of an
            # exam and the topics it will be asked on live here, and the
            # coursework list does not hold them.
            posts = [
                post for post in (course.get("posts") or []) if isinstance(post, dict)
            ]
            for index, post in enumerate(posts):
                title = str(post.get("title") or "").strip()
                said = str(post.get("text") or "").strip()
                who = str(post.get("author") or "").strip()
                when = str(post.get("date") or "").strip()
                if not title and not said:
                    continue
                head = f"Post: {title}" if title else "Post"
                if index == 0:
                    # The stream comes newest first, and "what is new in
                    # the classroom?" is a question that has to be
                    # answered from the top of it.
                    head += " -- the newest post in this course"
                if who:
                    head += f" -- posted by {who}"
                if when:
                    head += f" -- {when}"
                lines.append(head)
                if said:
                    lines.append(said)
            if course.get("error"):
                lines.append(
                    f"Note: the coursework of {course.get('name', 'this course')}"
                    f" could not be read ({course['error']})."
                )
            if course.get("posts_error"):
                lines.append(
                    f"Note: the posts of {course.get('name', 'this course')}"
                    f" could not be read ({course['posts_error']})."
                )
        add(
            "Your Google Classroom",
            "Your Google Classroom\n" + "\n".join(lines),
            "Google Classroom",
            "Google Classroom coursework",
        )

    def _fetch_classroom_record(self) -> dict[str, Any] | None:
        """Read the classroom live and store it.

        There are two ways in, and the student may have used either:
        the OAuth token (when a client id was configured) or the
        password session (when they simply gave their Google address
        and password).  The record that comes out is the same either
        way, so nothing downstream has to know which one was used.

        **Every Google account is read.**  A student can have more than
        one: the course account of their own and the account of a group
        they sit in.  A session belongs to the account that made it, so
        each one is read on its own and the courses are put together
        afterwards.

        **Only the course the question names is read**, when it names
        one.  Every course of the student is two pages of a browser,
        and a question about one course should not wait for the
        courses it says nothing about.
        """

        connections = self._google_connections()
        if not connections:
            return None
        courses: list[dict[str, Any]] = []
        for slot, _data in connections:
            courses.extend(self._the_courses_of(slot))
        if not courses:
            return None
        payload = {"courses": courses, "_fetched_at": time.time()}
        # A reading that holds less than the copy already kept is not a
        # newer truth, it is a worse reading.  Keeping it took away the
        # courses and the teacher's posts the student still had, and the
        # answer was then built on nothing.
        kept = self._cached_record("classroom", max_age=None) or {}
        if self._reading_is_thinner(payload, kept):
            self._notes.append(
                "Google Classroom was read, but the reading came back "
                "thinner than the one already kept, so the kept reading is "
                "used instead."
            )
            return None
        try:
            self.store.set_record(self.user, "classroom", payload)
        except Exception:  # noqa: BLE001 - a record that cannot be cached is still usable
            pass
        return payload

    def _the_courses_of(self, slot: str) -> list[dict[str, Any]]:
        """The courses of one Google account.

        One account, one reading.  A session belongs to the account that
        made it, so the accounts are read one after the other and their
        courses are put together by the caller.
        """

        token = self._google_access_token(slot)
        session = None if token else self._google_session(slot)
        if not token and not session:
            return []
        if not token:
            # A password session is read in a browser.  Google's pages
            # draw themselves with JavaScript, so a download of the HTML
            # brings back a shell with no student's data in it.
            record = self._classroom_in_a_browser(session, slot)
            return list((record or {}).get("courses") or [])
        try:
            course_list = google_api.courses(token)
        except google_api.GoogleError as error:
            self._notes.append(f"Google Classroom could not be read. {error}")
            return []
        courses: list[dict[str, Any]] = []
        named = self._course_named()
        for course in course_list:
            if named and not course_is(course, named):
                # The question named another course, and a course the
                # question says nothing about is not read.
                continue
            entry: dict[str, Any] = {
                "id": course.get("id", ""),
                "name": course.get("name", ""),
                "section": course.get("section", ""),
                "teacher": course.get("teacher", ""),
                "assignments": [],
                # The stream of the course: what the teacher posted.  The
                # OAuth API does not hand it over, so it is empty here and
                # the browser reading -- the one a student with a password
                # gets -- fills it.
                "posts": [],
                "error": "",
            }
            try:
                if token:
                    works = google_api.coursework(token, course.get("id", ""))
                else:
                    works = google_session_api.classroom_coursework(
                        session, course.get("id", "")
                    )
                for work in works:
                    entry["assignments"].append(
                        {
                            "title": work.get("title", ""),
                            "due": work.get("due") or "",
                            # OAuth work.state is publication state, not the
                            # student Classwork submission chip.
                            "state": "",
                            "link": work.get("link") or "",
                            "description": work.get("description") or "",
                            # The student's own state of this assignment:
                            # turned in, graded, or not handed in yet.
                            "submission_state": "",
                            # The mark the student got and the full marks
                            # it was out of.  Without these two there is
                            # nothing to work a CGPA out from, and a
                            # classroom full of assignments that cannot
                            # be marked is a classroom the student has to
                            # mark for themselves.
                            "assigned": work.get("assigned"),
                            "max_points": work.get("max_points"),
                        }
                    )
            except google_api.GoogleError as error:
                entry["error"] = str(error)[:160]
            # The student's own submissions, so that "what have I
            # missed" can tell an assignment that is not handed in from
            # one that is, and so that the mark comes with the work.
            try:
                if token:
                    submissions = google_api.submissions(token, course.get("id", ""))
                else:
                    submissions = google_session_api.classroom_submissions(
                        session, course.get("id", "")
                    )
                for submission in submissions:
                    for work in entry["assignments"]:
                        if work.get("title") == submission.get("title"):
                            work["submission_state"] = submission.get("state") or ""
                            if submission.get("assigned") is not None:
                                work["assigned"] = submission["assigned"]
                            break
            except google_api.GoogleError as error:
                entry["error"] = (entry["error"] + " " if entry["error"] else "") + (
                    f"the submissions could not be read ({error})"
                )
            courses.append(entry)
        return courses

    def _course_named(self) -> str:
        """The course the question names, if it names one.

        "CSE437 final exam syllabus" names a course, and a course is
        what a post belongs to: the answer is in that course's stream.
        Reading the whole classroom for it is a reading of every other
        course as well, and the student waits for all of them.

        A question that names no course is answered out of the whole
        classroom, because the answer could be in any of them.
        """

        codes = sorted(_course_codes_in(self._question))
        if not codes:
            return ""
        return codes[0]

    def _reading_is_thinner(
        self, fresh: dict[str, Any] | None, kept: dict[str, Any] | None
    ) -> bool:
        """Is this reading thinner than the one already kept?

        A reading that holds less is not a newer truth, it is a worse
        reading.  Keeping it took away the courses and the teacher's
        posts the student still had, and the answer was then built on
        nothing: the model read the classroom, found no words that
        answered the question, and said the sources did not answer it.

        **The courses are compared one by one.**  A question that names a
        course is answered out of that course, so a live reading holds
        that one course and leaves the others alone -- and that is not a
        thinner reading, it is a narrower one, and it is the newer
        truth.  What is thinner is a course that comes back with fewer
        assignments, or with fewer words in its posts, than it had last
        time -- and a reading that comes back with nothing at all.
        """

        kept_courses = {
            str(course.get("id") or ""): course
            for course in (kept or {}).get("courses") or []
            if str(course.get("id") or "")
        }
        if not kept_courses:
            # There is nothing to protect, so any reading is welcome.
            return False
        fresh_courses = [
            course
            for course in (fresh or {}).get("courses") or []
            if not course.get("skipped")
        ]
        if not fresh_courses:
            # Nothing came back, and there was something to lose.
            return True
        for course in fresh_courses:
            was = kept_courses.get(str(course.get("id") or ""))
            if was is None:
                continue
            if _course_weight(course) < _course_weight(was):
                return True
        return False

    def _classroom_in_a_browser(
        self, session: Any, slot: str = "google"
    ) -> dict[str, Any] | None:
        """The classroom of one Google account, read in a browser.

        The record that comes out is the same one the OAuth reader
        produces, so nothing downstream has to know which way the
        student connected.

        The session belongs to one Google account, and a student can
        have more than one, so the account it came from is named: the
        cookies go back where they came from and not into somebody
        else's connection.
        """

        try:
            payload = google_pages.classroom_snapshot(
                session, password=self._google_password(slot), only=self._course_named()
            )
        except Exception as error:  # noqa: BLE001 - a reading that fails is still an answer
            self._notes.append(f"Google Classroom could not be read. {error}")
            # The browser may have signed in again on the way to the
            # failure, and the cookies Google handed out on the way are
            # the session that is alive.  They are kept even though the
            # reading failed, so that the next reading starts from a
            # session that works instead of from the dead one again.
            self._keep_google_session(session, slot)
            return None
        self._keep_google_session(session, slot)
        for course in payload.get("courses") or []:
            if course.get("error"):
                self._notes.append(
                    f"The coursework of {course.get('name', 'a course')} could "
                    f"not be read: {course['error']}"
                )
        # The reading is **not** stored here.  There is more than one
        # Google account, and each of them is read on its own; the
        # reading that is stored is the one that holds them all.
        return payload

    def _fetch_calendar_record(self) -> list[dict[str, Any]] | None:
        """Read the calendar live and store it.

        ``None`` means the calendar could not be read at all -- it is
        not connected, or Google refused.  An empty list means it was
        read and there is nothing on it, and the two are different
        answers.
        """

        token = self._google_access_token()
        session = None if token else self._google_session()
        if not token and not session:
            return None
        if not token:
            # The calendar is drawn by JavaScript too, so a session is
            # read in a browser as well.
            try:
                events = google_pages.calendar_snapshot(
                    session, password=self._google_password()
                )
            except Exception as error:  # noqa: BLE001 - a reading that fails is still an answer
                self._notes.append(f"Google Calendar could not be read. {error}")
                # As with the classroom: a renewal that happened on the
                # way to the failure is kept, because it is the session
                # that works.
                self._keep_google_session(session)
                return None
            self._keep_google_session(session)
            payload = {"events": events, "_fetched_at": time.time()}
            try:
                self.store.set_record(self.user, "calendar", payload)
            except Exception:  # noqa: BLE001 - a record that cannot be cached is still usable
                pass
            return events
        try:
            events = google_api.upcoming_events(token)
        except google_api.GoogleError as error:
            self._notes.append(f"Google Calendar could not be read. {error}")
            return None
        payload = {"events": events, "_fetched_at": time.time()}
        try:
            self.store.set_record(self.user, "calendar", payload)
        except Exception:  # noqa: BLE001 - a record that cannot be cached is still usable
            pass
        return events

    def _collect_calendar(self, context: PersonalContext, add: Callable[..., None], topics: list[str]) -> None:
        """The calendar, read **live**.

        A deadline moves; an event is added.  So the calendar is read
        now, and the kept copy is only what is there when the reading
        fails -- and then the student is told that what they are
        reading is an older one.
        """

        record, older = self._live_or_stored("calendar", max_age=None)
        events = (record or {}).get("events")
        reason = self._take_notes()
        if events is None:
            if "calendar" in topics:
                state = self._google_state()
                if state in ("oauth", "session"):
                    context.notes.append(
                        "Google Calendar is connected for this account, but your "
                        "calendar could not be read."
                        + (f" {reason}" if reason else "")
                    )
                elif state == "linked":
                    context.notes.append(
                        "Google Calendar is connected for this account, but the "
                        "session it keeps has to be made again: press 'Sign in "
                        "again' on the Google card."
                        + (f" {reason}" if reason else "")
                    )
                else:
                    context.notes.append(
                        "Google Calendar is not connected for this account, so your "
                        "calendar could not be read."
                    )
            return
        if not events:
            if "calendar" in topics:
                context.notes.append(
                    "Google Calendar is connected, but no upcoming event could "
                    "be read from it."
                )
            return
        if older:
            context.notes.append(
                "Your Google Calendar could not be read just now, so what "
                "follows is an older reading of it."
            )
        lines = [
            f"Event: {event['title']} -- {event['start']}"
            + (f" -- {event['meet_link']}" if event.get("meet_link") else "")
            for event in events
        ]
        add(
            "Your Google Calendar",
            "Your Google Calendar\n" + "\n".join(lines),
            "Google Calendar",
            "Google Calendar events",
        )

    def _all_web_notes(self) -> list[dict[str, Any]]:
        """Every page the open web gave this account, newest first.

        The command that shows them needs **all** of them and not only the
        ones that match a question, so the matching is not done here.
        """

        try:
            stored = self.store.get_record(self.user, "web_notes") or {}
        except Exception:  # noqa: BLE001 - a memory that cannot be read is simply empty
            return []
        return [
            note
            for note in (stored.get("notes") or [])
            if isinstance(note, dict) and note.get("url")
        ]

    def _web_notes(self, question: str) -> list[dict[str, Any]]:
        """The pages the open web gave for this kind of question before.

        A question the university does not publish is answered from the
        open web, and the page it was answered from is kept.  The next
        time the same question comes, that page is read again instead of
        the web being searched for a second time, and the student is given
        the **same** address.

        The notes are matched on the question's own words, so a note is
        only found by the question it answers and not by every question
        that shares a word with it.
        """

        from . import web_memory

        try:
            stored = self.store.get_record(self.user, "web_notes") or {}
        except Exception:  # noqa: BLE001 - a memory that cannot be read is simply empty
            return []
        notes = [
            note
            for note in (stored.get("notes") or [])
            if isinstance(note, dict) and note.get("url")
        ]
        return web_memory.recalls(notes, question)

    def _collect_class_links(self, context: PersonalContext, add: Callable[..., None]) -> None:
        """The class links the teachers sent.

        The sheet of a class, the meeting of a class, the Zoom room of a
        class.  They arrive in the messages of the groups and they are
        kept there, so a student who asks for one afterwards is given
        the link itself and not a description of a link.

        The passage is added even when there is none: "no class link has
        arrived yet" is an answer, and without a passage the question
        fell through to the university's admissions pages.
        """

        record, _older = self._live_or_stored("whatsapp", max_age=None)
        links = [
            link
            for link in ((record or {}).get("class_links") or [])
            if isinstance(link, dict) and link.get("url")
        ]
        if not links:
            context.notes.append(
                "No class link has arrived on your linked phone yet -- no "
                "class sheet, no class meeting and no Zoom room."
            )
            add(
                "Your class links",
                "Your class links\n"
                "No class link has arrived on the linked phone for this "
                "account yet, so there is no class sheet, no class meeting "
                "and no Zoom room to show.  They appear here as the "
                "teachers send them.",
                "WhatsApp",
                "class links",
            )
            return

        add(
            "Your class links",
            class_links_api.passage(links),
            "WhatsApp",
            "class links",
        )

    def _collect_zoom(self, context: PersonalContext, add: Callable[..., None]) -> None:
        credentials = self._zoom_credentials()
        if not credentials.configured():
            context.notes.append(
                "Zoom is not connected for this account, so your meetings could "
                "not be read."
            )
            return
        try:
            meetings = zoom_api.list_meetings(credentials)
        except zoom_api.ZoomError as error:
            context.notes.append(f"Zoom could not be read: {error}")
            return
        lines = [
            f"Meeting: {meeting['topic']} -- {meeting['start']} -- {meeting['join_url']}"
            for meeting in meetings
        ]
        add("Your Zoom meetings", "Your Zoom meetings\n" + "\n".join(lines), "Zoom", "Zoom meetings")

    def _collect_whatsapp(
        self,
        context: PersonalContext,
        add: Callable[..., None],
        topics: list[str] | None = None,
        question: str = "",
    ) -> None:
        """WhatsApp is a door, not a source, unless it is connected.

        With the Cloud API set up, the messages the student receives in
        the groups the assistant is in are read as evidence.  Without it,
        the assistant can still *share* an answer into a group.

        The messages themselves are kept with the student's own record,
        by the refresher, so they are the student's messages and not a
        shared list that another student could be shown.  The recent
        ones are what an answer can use: a group produces a lot of
        traffic and a question about "what they said in the group"
        wants what was said, not everything that ever was.

        The messages that came through the **linked phone** are read even
        when the Cloud API is not set up.  The two are different doors
        into the same messages, and the phone is the one that was used:
        the assistant used to answer "what is the latest on WhatsApp?"
        with the news from the internet, because the Cloud API was not
        connected and the messages it already had were never looked at.

        **A question about WhatsApp is always answered from here.**  The
        passage is added even when there is nothing to show -- "no group
        message has arrived yet" is an answer, and without a passage the
        question fell through to the university's admissions pages and
        from there to the web.  The web cannot hold a group's messages;
        Meta's blog about WhatsApp's new features is not what the
        student asked.

        **The whole history is read, not only what arrives now.**  The
        phone pushes the conversations of every chat it has to a newly
        paired device, and the bridge asks for all of it.  The groups
        the student is in are listed with their names -- including the
        ones that have not said anything, which no list built from the
        messages could ever hold -- and the messages carry the time they
        were sent, so "what was said last week?" can be answered.
        """

        credentials = self.store.connector_for(self.user, "whatsapp")
        extra = (credentials or {}).get("extra") or {}
        groups = extra.get("groups") or []
        # The phone is read now.  A group that said something five
        # minutes ago may have said something else since, and the kept
        # copy is only what is there when the reading fails.
        record, older = self._live_or_stored("whatsapp", max_age=None)
        record = record or {}
        if older and record.get("messages"):
            context.notes.append(
                "Your phone could not be read just now, so what follows is an "
                "older reading of it."
            )
        linked_groups = [
            group for group in (record.get("group_list") or []) if isinstance(group, dict)
        ]
        if groups or linked_groups:
            lines = []
            for group in groups:
                lines.append(
                    f"WhatsApp group: {group.get('name', '')} -- {group.get('id', '')}"
                )
            for group in linked_groups:
                name = str(group.get("name") or "").strip()
                if not name:
                    continue
                members = group.get("participants")
                line = f"WhatsApp group: {name}"
                if members:
                    line += f" -- {members} members"
                unread = int(group.get("unread") or 0)
                if unread:
                    line += f" -- {unread} unread"
                lines.append(line)
            add(
                "Your WhatsApp groups",
                "Your WhatsApp groups\n" + "\n".join(lines),
                "WhatsApp",
                "WhatsApp groups",
            )

        # The messages are kept, not cached fresh: a group message from
        # yesterday is still yesterday's latest message, and the record
        # is only replaced when something new arrives.  A day's expiry
        # made the assistant forget what the group had said.
        messages = record.get("messages") or []
        known = tuple(
            str(row.get("code") or "") for row in getattr(self, "_register", []) or []
        )
        names = whatsapp_api.group_names(linked_groups)

        # The files that arrived with the messages: the exam notice that
        # is a PDF, the photograph of the noticeboard.  They were read
        # and saved, and their text is here as well -- so a question
        # about a file is answered from the file and not from the
        # group's chatter.  Each passage carries the sender, group and
        # sent time of the WhatsApp message that brought the file.
        media = [item for item in (record.get("media") or []) if isinstance(item, dict)]
        # The record was written by whichever build saved it, and an
        # older one wrote the file's name only.  The text is not lost
        # when that happened: it was saved into the corpus as the
        # student's own material, and it is read back out of there, so
        # a question about the file is answered from what the file
        # says and not from its name.
        from .media_memory import remembered_text as _remembered_text

        for item in media:
            if not str(item.get("text") or "").strip() and item.get("name"):
                item["text"] = _remembered_text(
                    self.settings, str(item["name"])
                )
        if media:
            message_meta: dict[str, dict[str, Any]] = {}
            for message in messages:
                if not isinstance(message, dict):
                    continue
                media_info = message.get("media")
                media_info = media_info if isinstance(media_info, dict) else {}
                name = str(
                    message.get("media_name")
                    or media_info.get("filename")
                    or ""
                ).strip()
                if not name:
                    continue
                message_meta[name] = {
                    "from": whatsapp_api.sender_name(message),
                    "group": whatsapp_api.group_name(message, names),
                    "timestamp": str(message.get("timestamp") or ""),
                    "kind": str(message.get("kind") or "live"),
                }
            for item in media:
                name = str(item.get("name") or "").strip()
                meta = message_meta.get(name, {})
                for key in ("from", "group", "timestamp", "kind"):
                    if not item.get(key) and meta.get(key):
                        item[key] = meta[key]
            lines = _file_passages(media, question)
            if lines:
                add(
                    "The files from your groups",
                    "The files from your groups\n" + "\n".join(lines),
                    "WhatsApp",
                    "Files from WhatsApp",
                )

        if not messages:
            if not credentials:
                context.notes.append(
                    "WhatsApp is not connected for this account, so no message "
                    "has been read from it."
                )
            add(
                "Your WhatsApp messages",
                "Your WhatsApp messages\n"
                "No message has arrived on the linked phone for this account "
                "yet, so there is nothing from a group of this university to "
                "show.  Messages from this university's own groups that name "
                "one of its courses appear here as they arrive.",
                "WhatsApp",
                "WhatsApp messages",
            )
            return

        # The messages of this university's own groups.  A group that is
        # not the university's is somebody else's conversation: it is not
        # evidence about this student's course.
        #
        # What is *learned* from a message is a narrower thing than what
        # is *shown* from it: only a message that names a course of this
        # university goes into the corpus, where it becomes citable
        # material.  A student asking "what did they say in the group?"
        # is asking what was said, and the answer is the messages.
        # Which groups are this university's.  The name says so when the
        # phone gives one; when it gives only the identifier, what the
        # group talks about says so -- a group in which CSE401 is
        # discussed is this university's, whatever the phone calls it.
        university_group_names = whatsapp_api.university_groups(
            messages, known_codes=known, names=names
        )
        # **Every** group the student is in is shown.  These are the
        # student's own messages on their own phone, and a student who
        # asks "what are my unread messages?" is asking about their own
        # groups -- including the ones that are not this university's.
        #
        # What is *learned* from a message is the narrower thing: only a
        # message of this university's groups that names a course of it
        # goes into the corpus, where it becomes citable material.  The
        # rest is shown but not learned from.
        from_groups = [
            message
            for message in messages
            if whatsapp_api.group_name(message, names)
        ]
        about_courses = [
            message
            for message in from_groups
            if whatsapp_api.group_name(message, names) in university_group_names
            and whatsapp_api.is_university_message(
                message, known_codes=known, group_is_university=True
            )
        ]
        if not from_groups:
            context.notes.append(
                f"Your linked phone has {len(messages)} message(s), and none of "
                "them is from a group -- they are one-to-one chats.  No group "
                "message has arrived yet."
            )
            add(
                "Your WhatsApp messages",
                "Your WhatsApp messages\n"
                f"The linked phone has delivered {len(messages)} message(s) to "
                "this account, and none of them is from a group -- they are "
                "one-to-one chats.  The messages of your groups appear here as "
                "they arrive.",
                "WhatsApp",
                "WhatsApp messages",
            )
            return

        # The newest message first.  The history arrives in whatever order
        # the phone pushes it, and "what is the latest" is a question
        # about the *time* of a message -- so the order is put right
        # here, from the times the messages carry.
        def when(message: dict[str, Any]) -> str:
            return str(message.get("timestamp") or "")

        ordered = sorted(from_groups, key=when, reverse=True)
        history_count = sum(
            1 for message in from_groups if str(message.get("kind") or "") == "history"
        )
        # How many messages of each group the student has not read.  The
        # phone keeps the count; the unread ones are the newest ones,
        # so the passage shows those.
        unread_by_group: dict[str, int] = {}
        for group in linked_groups:
            name = str(group.get("name") or "").strip()
            if not name:
                continue
            count = int(group.get("unread") or 0)
            if count:
                unread_by_group[name] = count
        unread_total = sum(unread_by_group.values())

        # The newest messages of each group, the group named.
        by_group: dict[str, list[dict[str, Any]]] = {}
        for message in ordered:
            name = whatsapp_api.group_name(message, names) or "a chat"
            by_group.setdefault(name, [])
            if len(by_group[name]) < 20:
                by_group[name].append(message)

        # **What the question matches.**  A student asks "did they post the
        # lab manual?" and the answer is one message, in one group, from
        # three days ago.  Showing the twenty newest messages of every
        # group instead buries it: the answer is somewhere in a wall of
        # text, and the wall is what the student reads.
        #
        # So the messages that match the question come first, and the rest
        # of the groups are only there when the question matches nothing
        # at all.
        #
        # **Every** message is matched, and not only the ones from a
        # group: a message in a one-to-one chat is the student's own
        # message, and a question that matches it is a question about it.
        matched = matching.best(
            question,
            messages,
            lambda message: (
                f"{whatsapp_api.group_name(message, names)} "
                f"{whatsapp_api.sender_name(message, '')} {message.get('text', '')}"
            ),
            limit=12,
        )
        matching_messages = [item for _score, item in matched]

        def line_of(message: dict[str, Any]) -> str:
            name = whatsapp_api.group_name(message, names)
            stamp = when(message)
            where = f" in {name}" if name else ""
            return (
                f"  Message from {whatsapp_api.sender_name(message)}{where}"
                + (f" on {stamp}" if stamp else "")
                + f": {message.get('text', '')}"
            )

        lines: list[str] = []
        if matching_messages:
            lines.append("What your phone said that matches your question:")
            for message in matching_messages:
                lines.append(line_of(message))
            lines.append("")
        # The newest messages of each group, under the groups that were not
        # already shown.
        shown = {id(message) for message in matching_messages}
        for name, messages in by_group.items():
            rest = [message for message in messages if id(message) not in shown]
            if not rest:
                continue
            head = f"{name}"
            if name in unread_by_group:
                head += f" -- {unread_by_group[name]} unread"
            lines.append(head)
            for message in rest:
                lines.append(line_of(message))
            lines.append("")

        parts = [f"{len(from_groups)} from your groups"]
        if matching_messages:
            parts.append(f"{len(matching_messages)} matching your question")
        if university_group_names:
            parts.append(
                f"{len(university_group_names)} of them this university's"
            )
        if history_count:
            parts.append(f"{history_count} of them from the history of the phone")
        if unread_total:
            parts.append(f"{unread_total} of them unread")
        header = "Your WhatsApp messages (" + ", ".join(parts) + ")"
        if not about_courses:
            context.notes.append(
                f"{len(from_groups)} message(s) have arrived from your groups, "
                "and none of them is from a group of this university naming "
                "one of its courses, so none of them has been learned from "
                "yet."
            )
        add(
            "Your WhatsApp messages",
            header + "\n" + "\n".join(lines).rstrip(),
            "WhatsApp",
            "WhatsApp messages",
        )

    # -- the commands ---------------------------------------------------

    def command_records(self) -> "Records":
        """The student's own connected services, for the commands.

        The commands are not questions, so they are not answered by a
        language model: they are answered by the services themselves.
        This is where those services are read -- the same records the
        refresher keeps current, and the same live calls it would make,
        so a command and an answer about the same thing do not disagree.

        A service that could not be read is named in ``unread_sources``
        rather than being passed over silently.  "Nothing is missing"
        and "I could not look" are different sentences, and only one of
        them is true.
        """

        from .commands import Records

        records = Records()

        # Google Classroom: the courses and the coursework.
        record = self._cached_record("classroom", max_age=300)
        courses = (record or {}).get("courses")
        if courses is None:
            record = self._fetch_classroom_record()
            courses = (record or {}).get("courses")
        if courses:
            records.courses = courses
        else:
            records.unread_sources.append("Google Classroom")

        # Google Calendar: what is next.
        record = self._cached_record("calendar", max_age=300)
        events = (record or {}).get("events")
        if events is None:
            events = self._fetch_calendar_record()
        if events is not None:
            records.events = events
        else:
            records.unread_sources.append("Google Calendar")

        # WhatsApp: the groups the student is in and the messages of them.
        # The messages are kept, not cached fresh: a message from
        # yesterday is still yesterday's message.
        record = self._cached_record("whatsapp", max_age=604800.0) or {}
        records.groups = [
            group for group in (record.get("group_list") or []) if isinstance(group, dict)
        ]
        records.messages = [
            message
            for message in (record.get("messages") or [])
            if isinstance(message, dict)
        ]
        records.class_links = [
            link
            for link in (record.get("class_links") or [])
            if isinstance(link, dict) and link.get("url")
        ]
        # The files that arrived on the phone.  A file is a notice as
        # often as it is a picture, and a student who asks what they
        # have missed has to be told that one has come.
        records.media = [
            item
            for item in (record.get("media") or [])
            if isinstance(item, dict) and item.get("name")
        ]
        if not records.groups and not records.messages:
            records.unread_sources.append("WhatsApp")

        # The pages of the open web that PUPA looked up for this account.
        # They are kept so that the student can see what was looked up and
        # go to the page themselves.
        records.web_notes = self._all_web_notes()

        # The credit hours of the student's courses, from the register in
        # their own SIMS record.  A CGPA is a credit-weighted number, so
        # without these the command can only give an average -- and it
        # says so, rather than calling an average a CGPA.
        records.credits = self._credit_hours()

        # And the student's own exams, which are in the same register.
        # An exam is not an assignment, and a command that says what is
        # due has to look in both places.
        records.exams = self._exam_rows()

        # The rest of the register: the courses they are in now, when
        # their classes meet, and the grades they have.  A command that
        # says everything about a course needs all three -- the
        # classroom says what the work is, and the register says what
        # the course *is*.
        records.registered = self._register_rows("courses")
        records.schedule = self._register_rows("schedule")
        records.results = self._result_rows()

        # What the student has told PUPA about herself, the reminders she
        # has asked for, what is worth her attention, and the
        # conversations she had before.  These are the student's own
        # account, read from the account's own files.
        records.profile = self._profile_facts()
        records.reminders = self._reminders()
        records.important = self._important_items(records)
        records.chats = self._past_chats()

        return records

    def _data_dir(self) -> Path:
        """Where this account's own files live.

        The reminders and the profile are kept in files beside the
        account database, because they are the student's own words and
        their own times, and they belong with the account rather than in
        the service's memory.
        """

        return getattr(self.settings, "data_dir", None) or Path("data")

    def _profile_facts(self) -> list[dict[str, Any]]:
        """What the student has told PUPA about herself."""

        from .profile import Profile, profile_path

        try:
            profile = Profile(profile_path(self._data_dir(), str(self.user.id)))
        except Exception:  # noqa: BLE001 - a profile that cannot be read is simply empty
            return []
        return profile.summary()

    def _reminders(self) -> list[dict[str, Any]]:
        """The reminders the student has asked for."""

        from .reminders import ReminderStore, reminders_path

        try:
            store = ReminderStore(reminders_path(self._data_dir(), str(self.user.id)))
        except Exception:  # noqa: BLE001 - no reminders if the file cannot be read
            return []
        return [item.to_dict() for item in store.all()]

    def _important_items(self, records: "Records") -> list[dict[str, Any]]:
        """The things worth telling the student about.

        This is the same triage the announcements use, so that the list
        on the panel and the sentence PUPA says are never two different
        opinions about the same message.
        """

        from .important import triage

        try:
            found = triage(
                records.courses,
                records.messages,
                records.groups,
                links=records.class_links,
            )
        except Exception:  # noqa: BLE001 - nothing to say is not a failure
            return []
        return [item.to_dict() for item in found]

    def _past_chats(self) -> list[dict[str, Any]]:
        """The conversations this student had before.

        They are kept with the account, so they are still here after the
        service has been restarted.  The list is the student's own: it is
        read through the signed-in user, and no endpoint anywhere takes
        a student id.
        """

        try:
            return self.store.list_conversations(self.user)
        except Exception:  # noqa: BLE001 - no chats if they cannot be read
            return []

    def _credit_hours(self) -> dict[str, float]:
        """The credit hours of the student's courses, from their register.

        The register is the student's own list of the courses they are
        taking, and the credit hours are printed in a column of it.
        That column is the only place a credit number comes from: it is
        the university's own distribution, and a number made up here
        would be a number the university never printed.
        """

        try:
            stored = self.store.get_record(self.user, "sims") or {}
        except Exception:  # noqa: BLE001 - a record that cannot be read has no credits
            return {}
        facts = stored.get("facts") or []
        rows = [
            str(fact.get("label", "") or "")
            for fact in facts
            if isinstance(fact, dict)
            and str(fact.get("section", "")).strip().lower() == "courses"
        ]
        rows = [row for row in rows if row]
        if not rows:
            return {}
        from .calculate import register_credits

        return register_credits(rows)

    def _register_rows(self, section: str) -> list[dict[str, Any]]:
        """One part of the student's own register, read as rows.

        The register is read in pieces -- the courses they are in, when
        their classes meet, the exams they have -- and each piece is a
        row with a course code on it.  The piece that holds the results
        writes the term in front of the row, and that is taken off
        before the row is read: the key of the first piece would then
        be the term and the word "course" together, and it is not a key
        the reader knows.
        """

        try:
            stored = self.store.get_record(self.user, "sims") or {}
        except Exception:  # noqa: BLE001 - a record that cannot be read has no rows
            return []
        facts = stored.get("facts") or []
        labels = [
            str(fact.get("label", "") or "")
            for fact in facts
            if isinstance(fact, dict)
            and str(fact.get("section", "")).strip().lower() == section
        ]
        from .crosscheck import parse_row

        found: list[dict[str, Any]] = []
        for text in labels:
            row = parse_row(text)
            if row is None:
                continue
            found.append(
                {
                    "code": row.code,
                    "section": row.section,
                    "term": str(row.fields.get("semester", "") or ""),
                    "title": str(
                        row.fields.get("course title", "")
                        or row.fields.get("title", "")
                        or ""
                    ),
                    "credit": str(row.fields.get("credit", "") or ""),
                    "faculty": str(row.fields.get("faculty", "") or ""),
                    "day": str(row.fields.get("day", "") or ""),
                    "start": str(row.fields.get("start", "") or ""),
                    "end": str(row.fields.get("end", "") or ""),
                    "room": str(row.fields.get("room", "") or ""),
                    "campus": str(row.fields.get("campus", "") or ""),
                    "date": str(row.fields.get("date", "") or ""),
                }
            )
        return found

    def _result_rows(self) -> list[dict[str, Any]]:
        """The results the student has, with the term they were got in.

        The register writes the term in front of the row: "Spring-24 --
        Course: CSE107; Title: ...; Grade: A".  The term is taken off
        before the row is read, because the key of the first piece
        would then be the term and the word "course" together -- and it
        is kept, because a grade without the term it was got in is half
        a fact.
        """

        try:
            stored = self.store.get_record(self.user, "sims") or {}
        except Exception:  # noqa: BLE001 - a record that cannot be read has no rows
            return []
        facts = stored.get("facts") or []
        labels = [
            str(fact.get("label", "") or "")
            for fact in facts
            if isinstance(fact, dict)
            and str(fact.get("section", "")).strip().lower() == "results"
        ]
        from .crosscheck import parse_row

        found: list[dict[str, Any]] = []
        for text in labels:
            term = ""
            head, sep, tail = text.partition("--")
            if sep and head.strip():
                term = head.strip()
                text = tail.strip()
            row = parse_row(text)
            if row is None:
                continue
            found.append(
                {
                    "code": row.code,
                    "section": row.section,
                    "term": term,
                    "title": str(row.fields.get("title", "") or ""),
                    "credit": str(row.fields.get("credit", "") or ""),
                    "grade": str(row.fields.get("grade", "") or ""),
                }
            )
        return found

    def _exam_rows(self) -> list[dict[str, Any]]:
        """The student's own exams, from their own register.

        The exam schedule is the student's own row of the university's
        exam schedule: the course, the day, the room and the time.  It
        is the only place an exam date comes from -- and an exam the
        student has is an exam the student is to be told about, in the
        same answer as the work that is due.
        """

        try:
            stored = self.store.get_record(self.user, "sims") or {}
        except Exception:  # noqa: BLE001 - a record that cannot be read has no exams
            return []
        facts = stored.get("facts") or []
        labels = [
            str(fact.get("label", "") or "")
            for fact in facts
            if isinstance(fact, dict)
            and str(fact.get("section", "")).strip().lower() == "exam"
        ]
        from .crosscheck import parse_row

        found: list[dict[str, Any]] = []
        for text in labels:
            row = parse_row(text)
            if row is None:
                continue
            found.append(
                {
                    "code": row.code,
                    "section": row.section,
                    "date": row.fields.get("date", ""),
                    "start": row.fields.get("start", ""),
                    "end": row.fields.get("end", ""),
                    "room": row.fields.get("room", ""),
                    "campus": row.fields.get("campus", ""),
                    "faculty": row.fields.get("faculty", ""),
                }
            )
        return found

    def notices(self) -> list[dict[str, str]]:
        """What is new since PUPA last looked.

        The notices are the ones a student would want to be told and
        would not think to ask for: work that is about to be due, work
        that has just appeared, and a message that has not been read.

        Each notice is given **once**.  The state of what was told is
        kept here, so a deadline two days away is news on Monday and
        nagging on Tuesday.
        """

        from .commands import notices as compute_notices

        records = self.command_records()
        try:
            stored = self.store.get_record(self.user, "notices") or {}
        except Exception:  # noqa: BLE001 - a record that cannot be read is simply not remembered
            stored = {}
        found, state = compute_notices(records, stored.get("state"))
        try:
            self.store.set_record(
                self.user, "notices", {"state": state, "_fetched_at": time.time()}
            )
        except Exception:  # noqa: BLE001 - a state that cannot be saved is only a repeat
            pass
        return found


def share_to_whatsapp(text: str, *, phone: str = "") -> str:
    """The link that opens WhatsApp with an answer ready to send."""

    return whatsapp_api.share_url(text, phone=phone)


def dumps(payload: Any) -> str:
    return json.dumps(payload, ensure_ascii=False)
