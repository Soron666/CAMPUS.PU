"""What PUPA can answer.

A student who opens the app and is met by a text box does not know what
to type.  This file is the answer to "what can she do?", and it is kept
in one place so that the welcome screen, the cat's bubble and the help
command cannot drift apart.

The list has two halves:

* **Your own record** -- what comes out of the student's own account:
  her attendance, her results, her work, her day.  These need an
  account, and some of them need a connection as well.

* **The university** -- what the corpus answers: admissions, credits,
  fees, examinations, the library, the hostels.  These are asked as
  ordinary questions and answered with the source attached.

The commands -- the things PUPA *does* rather than answers -- are not
written out here.  They live in :mod:`campus_pu.commands`, and the
service reads them from there, so there is one list of them and not two.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class Capability:
    """One thing the student can ask for.

    ``command`` is set when the thing is a command rather than a
    question: the interface then runs the command instead of sending the
    line to the model, which is both faster and exact.
    """

    title: str
    question: str
    command: str = ""
    #: True when the answer needs the student's own account.
    needs_account: bool = True
    #: True when it also needs a connection -- a classroom, a calendar.
    needs_connection: bool = False


@dataclass(frozen=True)
class Group:
    """A set of things that belong together."""

    key: str
    title: str
    blurb: str
    items: tuple[Capability, ...]


#: What the student's own record can answer.
RECORD = Group(
    key="record",
    title="Your own record",
    blurb=(
        "Read from your own account, with your own credentials. "
        "Connect SIMS or Google Classroom and these answer for you."
    ),
    items=(
        Capability(
            "Your day",
            "What is on today?",
            command="today",
        ),
        Capability(
            "A plan for the week",
            "Plan my week",
            command="plan",
        ),
        Capability(
            "Your assignments",
            "What assignments do I have?",
            command="assignments",
        ),
        Capability(
            "What you have missed",
            "What have I missed?",
            command="missing",
        ),
        Capability(
            "What is due this week",
            "What is due this week?",
            command="due",
        ),
        Capability(
            "Your next classes",
            "When is my next class?",
            command="classes",
        ),
        Capability(
            "Your attendance",
            "What is my attendance so far?",
        ),
        Capability(
            "Your results",
            "What are my results so far?",
        ),
        Capability(
            "Your CGPA",
            "What is my CGPA?",
            command="cgpa",
        ),
        Capability(
            "What is due to pay",
            "How much is due?",
        ),
        Capability(
            "What your groups said",
            "What was said in the group?",
        ),
        Capability(
            "Your reminders",
            "Show my reminders",
            command="reminders",
        ),
        Capability(
            "What matters right now",
            "What matters right now?",
            command="important",
        ),
    ),
)


#: What the corpus answers.
UNIVERSITY = Group(
    key="university",
    title="The university",
    blurb=(
        "Answered from the university's own documents, with the source "
        "attached. When the documents do not cover it, PUPA says so."
    ),
    items=(
        Capability(
            "Admission requirements",
            "What are the admission requirements for undergraduate programmes?",
            needs_account=False,
        ),
        Capability(
            "Credit distribution",
            "What is the credit distribution of the BSc in CSE programme?",
            needs_account=False,
        ),
        Capability(
            "Tuition fees",
            "What is the tuition fee for the BSc in CSE programme?",
            needs_account=False,
        ),
        Capability(
            "Examinations and results",
            "How are examinations held and when are the results published?",
            needs_account=False,
        ),
        Capability(
            "Library rules",
            "What is the library fine for a late book?",
            needs_account=False,
        ),
        Capability(
            "Hostels",
            "What are the hostel rules for the students?",
            needs_account=False,
        ),
        Capability(
            "The department",
            "Who is the chairman of the Department of Computer Science and Engineering?",
            needs_account=False,
        ),
        Capability(
            "A question she cannot answer",
            "What is the Wi-Fi password on campus?",
            needs_account=False,
        ),
    ),
)


#: Every group, in the order they are shown.
GROUPS: tuple[Group, ...] = (RECORD, UNIVERSITY)


def groups() -> list[dict[str, Any]]:
    """The groups, for the interface."""

    return [
        {
            "key": group.key,
            "title": group.title,
            "blurb": group.blurb,
            "items": [
                {
                    "title": item.title,
                    "question": item.question,
                    "command": item.command,
                    "needs_account": item.needs_account,
                    "needs_connection": item.needs_connection,
                }
                for item in group.items
            ],
        }
        for group in GROUPS
    ]


def tips() -> list[str]:
    """The lines PUPA says when there is nothing else to say.

    They are short on purpose: this is a bubble beside a cat, not a
    paragraph.  Each one names something she can really do, so a student
    who reads one knows what to try next.
    """

    return [
        "Ask me about your attendance.",
        "Ask me what is due this week.",
        "Ask me about the credit distribution.",
        "Ask me to plan your week.",
        "Ask me what you have missed.",
        "Ask me about the library.",
        "Ask me what matters right now.",
    ]
