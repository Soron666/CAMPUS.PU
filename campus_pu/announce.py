"""What PUPA has been doing, said out loud.

An assistant that reads a student's Classroom, their calendar and their
WhatsApp groups all day and then says nothing about it feels like
something is happening behind a curtain.  The student cannot tell the
difference between "PUPA checked and there was nothing" and "PUPA is
broken", and they cannot tell whether the feature is worth having.

So PUPA says what she did.  Not a log -- a sentence: "I read 3 new
assignments from Google Classroom and 2 messages from CSE-321."  The
point is not to be thorough.  The point is that a student who asks
"did you see my homework?" gets an answer that is about *their* data
and not about the assistant's general capability.

The module is kept apart from the refresher on purpose.  The refresher
knows how to fetch; this knows how to say it.  That split is what lets
the wording be changed without touching a single network call, and it
lets the wording be tested with nothing but a dictionary of counts.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

#: The measure words the wording knows how to say.  Anything else is
#: counted but not spoken of, because a sentence that names a measure
#: nobody understands is worse than no sentence.
_UNITS = {
    "courses": "course",
    "assignments": "assignment",
    "events": "event",
    "groups": "group",
    "messages": "message",
    "pages": "page",
    "documents": "document",
    "files": "file",
    "terms": "phrase",
}


@dataclass
class Announcement:
    """One line about something PUPA did or learned."""

    kind: str
    title: str
    text: str
    source: str = ""
    at: float = field(default_factory=time.time)
    #: The address this announcement is about, when it is about one.
    #: The desktop notification opens it when it is clicked, so a
    #: student who is told that a class meeting has been posted can go
    #: straight to it.
    url: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "title": self.title,
            "text": self.text,
            "source": self.source,
            "at": self.at,
            "url": self.url,
        }


def _plural(count: int, unit: str) -> str:
    """``3 assignments``, ``1 assignment``."""

    if count == 1:
        return f"{count} {unit}"
    return f"{count} {unit}s"


def _source_name(source: str) -> str:
    """The name a student would use for a connector."""

    names = {
        "classroom": "Google Classroom",
        "calendar": "Google Calendar",
        "whatsapp": "WhatsApp",
        "sims": "SIMS",
        "zoom": "Zoom",
        "website": "the university website",
        "facebook": "Facebook",
    }
    return names.get(source, source.replace("_", " ").title())


def from_counts(
    counts: dict[str, dict[str, int]],
    previous: dict[str, dict[str, int]] | None = None,
) -> list[Announcement]:
    """Say what grew since the last look.

    ``counts`` is what is there now and ``previous`` is what was there
    last time, both shaped ``{source: {measure: number}}``.  Only the
    growth is spoken of: saying "I read 12 assignments" every hour is
    how a student learns to stop reading the panel.
    """

    previous = previous or {}
    found: list[Announcement] = []
    for source, measures in sorted(counts.items()):
        was = previous.get(source, {})
        parts: list[str] = []
        for measure, number in sorted(measures.items()):
            before = int(was.get(measure, 0) or 0)
            grown = int(number) - before
            if grown <= 0:
                continue
            unit = _UNITS.get(measure, measure.replace("_", " "))
            parts.append(_plural(grown, unit))
        if not parts:
            continue
        listed = ", ".join(parts)
        found.append(
            Announcement(
                kind="read",
                title=f"I read {_source_name(source)}",
                text=f"I read {listed} from {_source_name(source)}.",
                source=source,
            )
        )
    return found


def still_connected(
    counts: dict[str, dict[str, int]],
    previous: dict[str, dict[str, int]] | None = None,
) -> list[Announcement]:
    """Say what PUPA could **not** read.

    This is the other half of :func:`from_counts`, and it is the more
    important one.  A student whose WhatsApp bridge is down has to be
    told that, because otherwise "no new messages" reads as "there were
    no new messages" when the truth is "I could not look".
    """

    previous = previous or {}
    found: list[Announcement] = []
    for source, measures in sorted(counts.items()):
        was = previous.get(source, {})
        for measure, number in sorted(measures.items()):
            if number >= 0:
                continue
            before = int(was.get(measure, 0) or 0)
            if before < 0:
                # It was already broken last time and nothing changed,
                # so saying it again would only be noise.
                continue
            unit = _UNITS.get(measure, measure.replace("_", " "))
            found.append(
                Announcement(
                    kind="unread",
                    title=f"{_source_name(source)} could not be read",
                    text=(
                        f"I could not read your {_source_name(source)} this time, "
                        f"so I do not know whether anything new is there."
                    ),
                    source=source,
                )
            )
            break
    return found


def learned(phrase: str, expansion: str) -> Announcement:
    """Say that a new piece of the student's own shorthand was learned."""

    return Announcement(
        kind="learned",
        title="I learned something",
        text=f"I learned that when you write **{phrase}** you mean **{expansion}**.",
        source="memory",
    )


def learned_many(count: int) -> Announcement:
    """Say that a number of new phrases were learned at once."""

    if count <= 1:
        return Announcement(
            kind="learned",
            title="I learned something",
            text="I learned a new way of saying something.",
            source="memory",
        )
    return Announcement(
        kind="learned",
        title="I learned something",
        text=f"I learned {count} new ways of saying things.",
        source="memory",
    )


def due_reminder(reminder: Any) -> Announcement:
    """Say that a reminder is due.

    The sentence names the thing and the moment, because a student who
    hears "you have a reminder" has to remember what it was about.
    """

    from .reminders import speakable

    return Announcement(
        kind="reminder",
        title="Your reminder",
        text=speakable(reminder),
        source="reminders",
    )


def important_item(item: dict[str, Any]) -> Announcement:
    """Say that something worth knowing was found.

    The reason is in the sentence, because a student told that
    something matters is entitled to know why it was picked out.
    """

    title = str(item.get("title", "") or "").strip() or "Something needs you"
    why = str(item.get("why", "") or "").strip()
    detail = str(item.get("detail", "") or "").strip()
    text = f"**{title}**"
    if why:
        text += f" — {why}."
    if detail:
        text += f"\n\n{detail[:300]}"
    return Announcement(
        kind="important",
        title="Something needs you",
        text=text,
        source=str(item.get("source", "") or ""),
    )


def digest(announcements: list[Announcement]) -> str:
    """The announcements as one paragraph, for the bubble under PUPA."""

    lines = [item.text for item in announcements if item.text]
    if not lines:
        return ""
    return " ".join(lines)


def summary(counts: dict[str, dict[str, int]]) -> str:
    """A one-line account of what PUPA can see right now.

    This is the answer to "what do you know about me", and it is honest
    by construction: it names the sources and the counts that are
    actually there.
    """

    parts: list[str] = []
    for source, measures in sorted(counts.items()):
        words = [
            _plural(int(number), _UNITS.get(measure, measure.replace("_", " ")))
            for measure, number in sorted(measures.items())
            if int(number) > 0
        ]
        if words:
            parts.append(f"{_source_name(source)} ({', '.join(words)})")
    if not parts:
        return "I have nothing of yours yet -- connect a service and I will start reading it."
    return "Right now I have read: " + "; ".join(parts) + "."


__all__ = [
    "Announcement",
    "digest",
    "due_reminder",
    "from_counts",
    "important_item",
    "learned",
    "learned_many",
    "still_connected",
    "summary",
]
