"""The surprise.

A student who uses CAMPUS.PU every day should have something to look
forward to that is not a question they had to ask.  So PUPA does
something on her own now and then.

The rule that makes this worth doing is that **the surprise may not be
wrong**:

* either it is a true thing about the student's own data -- the work
  that is due, the phrase they taught, the number of questions they have
  asked -- and the payload says where it came from, so it can be checked;
* or it is pure art, a drawing of a cat, which cannot be false because
  it says nothing about the world.

There is no third kind.  There is no model here that could invent a
kindness, and there is no encouragement that is not attached to
something real.  A surprise that might be a lie is not a surprise; it is
a small disappointment with a bow on it.

The other rule is that it is **rare**.  One surprise a day is a surprise.
One a minute is a noise, and the student learns to close the panel
without reading it.  The rate limit is kept by the caller, in the
account's own record, and it is measured in days because that is the
unit in which "now and then" means something.
"""

from __future__ import annotations

import random
import time
from dataclasses import dataclass, field
from typing import Any

from .commands import is_turned_in, state_is_unknown

#: The drawings.  Pure art: a cat, and something for the cat to be doing
#: about.  They are in a fenced block so that the page keeps their
#: spacing.
_ART: tuple[tuple[str, str], ...] = (
    (
        "gift",
        "```\\n"
        "   /\\   /\\_/\\\\n"
        "  ( o.o )  ^\\n"
        "   > ^ <  /|\\n"
        "  _|   |_/ |\\n"
        "```",
    ),
    (
        "confetti",
        "```\\n"
        "  *  .  *  .\\n"
        "   \\  |  /\\n"
        "  ( o.o )  *\\n"
        "   > ^ <   .\\n"
        "  _|   |_/ |\\n"
        "```",
    ),
    (
        "sparkle",
        "```\\n"
        "     \\ | /\\n"
        "      o.o\\n"
        "     > ^ <   *\\n"
        "    _|   |_\\n"
        "```",
    ),
)

#: The things PUPA can say when there is nothing true to point at.  They
#: are warm and they are empty, which is the honest shape of a greeting.
_SMALL_TALK: tuple[str, ...] = (
    "I am here. Ask me anything about your semester — I have read it all.",
    "I fetched your paperwork while you were away. Nothing is on fire.",
    "I brushed my paw. That is what I was doing. Ask me something.",
    "Still here. Still reading your groups. Still not saying anything wrong.",
)


@dataclass
class Surprise:
    """One small thing PUPA did on her own."""

    kind: str
    title: str
    text: str
    why: str = ""
    art: str = ""
    #: The name of the drawing, so the page can pick the picture to put
    #: next to the cat rather than reading the drawing itself.
    art_kind: str = ""
    act: str = "surprise"
    at: float = field(default_factory=time.time)

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "title": self.title,
            "text": self.text,
            "why": self.why,
            "art": self.art,
            "art_kind": self.art_kind,
            "act": self.act,
            "at": self.at,
        }


def _art(name: str = "") -> tuple[str, str]:
    """A drawing, and the name of it."""

    if name:
        for known, drawing in _ART:
            if known == name:
                return known, drawing
    known, drawing = random.choice(_ART)
    return known, drawing


def _plan_surprise(courses: list[dict[str, Any]]) -> Surprise | None:
    """The work that is due soon, written out as a plan.

    It is a true thing: it comes from the student's own classroom, and
    the due dates in it are the ones Google Classroom printed.
    """

    soon: list[str] = []
    quiet: list[str] = []
    for course in courses or []:
        for work in course.get("assignments") or []:
            title = str(work.get("title") or "").strip()
            due = str(work.get("due") or "").strip()
            if not title or not due:
                continue
            if is_turned_in(work):
                continue
            course_name = str(course.get("name") or "").strip()
            line = f"- {course_name} — {title} (due {due[:10]})"
            # The classroom says nothing about this one, so it is not
            # said that the student has not handed it in.
            if state_is_unknown(work):
                quiet.append(line)
            else:
                soon.append(line)
    if not soon and not quiet:
        return None
    parts: list[str] = []
    if soon:
        parts.append(
            "You have not turned in these yet, so I wrote them down for you:"
        )
        parts.append("\n".join(soon[:4]))
        if len(soon) > 4:
            parts.append(f"...and {len(soon) - 4} more.")
    if quiet:
        parts.append(
            "I could not verify from the available Classroom data whether these "
            "have been handed in, so I wrote them down for you:"
        )
        parts.append("\n".join(quiet[:4]))
        if len(quiet) > 4:
            parts.append(f"...and {len(quiet) - 4} more.")
    return Surprise(
        kind="plan",
        title="I made you a list",
        text="\n\n".join(parts),
        why="from the coursework in your own classrooms",
    )


def _found_surprise(items: list[dict[str, Any]]) -> Surprise | None:
    """Something PUPA found that is worth a look."""

    if not items:
        return None
    first = items[0]
    title = str(first.get("title") or "").strip()
    detail = str(first.get("detail") or "").strip()
    if not title:
        return None
    text = f"**{title}**"
    if detail:
        text += f"\n\n{detail[:200]}"
    return Surprise(
        kind="found",
        title="I found something",
        text=text,
        why=str(first.get("why") or ""),
    )


def _memory_surprise(phrases: list[dict[str, Any]]) -> Surprise | None:
    """A word the student taught, remembered out loud."""

    if not phrases:
        return None
    known = phrases[0]
    phrase = str(known.get("phrase") or "").strip()
    expansion = str(known.get("expansion") or "").strip()
    if not phrase or not expansion:
        return None
    count = int(known.get("count") or 1)
    times = "once" if count == 1 else f"{count} times"
    return Surprise(
        kind="memory",
        title="I remembered",
        text=(
            f"You taught me that **{phrase}** means **{expansion}**, and I have "
            f"used it {times}. I am never going to forget that."
        ),
        why="from the shorthand you taught me",
    )


def _streak_surprise(questions: int) -> Surprise | None:
    """How much the student has asked."""

    if questions < 5:
        return None
    return Surprise(
        kind="streak",
        title="I am counting",
        text=(
            f"You have asked me {questions} questions now. I keep every one of "
            "them, so you never have to ask the same thing twice."
        ),
        why="from the conversations I have kept for you",
    )


def _profile_surprise(facts: list[dict[str, Any]]) -> Surprise | None:
    """Something the student told PUPA about herself."""

    if not facts:
        return None
    known = facts[0]
    key = str(known.get("key") or "").strip()
    value = str(known.get("value") or "").strip()
    if not key or not value:
        return None
    return Surprise(
        kind="profile",
        title="I know you",
        text=f"I know that your {key} is {value}. I am not going to ask you again.",
        why="from what you told me about yourself",
    )


def _small_talk_surprise() -> Surprise:
    """Nothing true to point at, so something warm and empty."""

    return Surprise(
        kind="chat",
        title="Just so you know",
        text=random.choice(_SMALL_TALK),
        why="nothing to report, so I am only saying hello",
    )


def choose(state: dict[str, Any], avoid: str = "") -> Surprise:
    """The surprise PUPA does next.

    ``state`` is what is known about the student: their coursework, the
    important items, the phrases they taught, the facts they gave, and
    how many questions they have asked.  ``avoid`` is the kind of the
    last surprise, so that two surprises in a row are not the same
    surprise.

    The order of preference is deliberate: the true things first, and the
    warm nothing only when there is nothing true to say.
    """

    candidates = (
        ("plan", lambda: _plan_surprise(state.get("courses") or [])),
        ("found", lambda: _found_surprise(state.get("important") or [])),
        ("memory", lambda: _memory_surprise(state.get("phrases") or [])),
        ("profile", lambda: _profile_surprise(state.get("facts") or [])),
        ("streak", lambda: _streak_surprise(int(state.get("questions") or 0))),
    )
    options = [item for item in candidates if item[0] != avoid]
    random.shuffle(options)
    for kind, build in options:
        found = build()
        if found is not None:
            name, drawing = _art()
            found.art = drawing
            found.art_kind = name
            return found
    surprise = _small_talk_surprise()
    name, drawing = _art()
    surprise.art = drawing
    surprise.art_kind = name
    return surprise


__all__ = ["Surprise", "choose"]
