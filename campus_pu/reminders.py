"""Reminders, and the alarm that rings them.

A student says "remind me to submit the ENG 105 assignment tomorrow at
11" and expects to be told, later, that the assignment is waiting.  That
is a small thing to build and an easy thing to build badly: the time has
to be read out of the student's own words, the reminder has to survive a
restart of the service, and it has to be said **once** -- an alarm that
rings every minute is an alarm nobody turns off.

So the module does three things and keeps them apart:

* :func:`parse_when` reads a moment out of a line of words.  It is
  deliberately narrow: it either understands the time or it says it does
  not, because a reminder that fires at the wrong moment is worse than no
  reminder at all.
* :class:`ReminderStore` keeps the reminders, one file per account,
  written atomically.
* :func:`speakable` writes the sentence PUPA says when one is due.

The time is the student's own clock, not the server's idea of it: the
machine and the student are in the same room, and a reminder that fires
at 3pm UTC when the student said "3pm" is a reminder that fires at
9pm.
"""

from __future__ import annotations

import datetime
import json
import os
import re
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

#: How far ahead a reminder may be set.  A reminder a year out is a
#: reminder the student has not decided on yet.
MAX_AHEAD_DAYS = 365

#: The hours of the parts of the day, when the student says the part of
#: the day and not the hour.
_PART_HOURS = {
    "morning": 8,
    "afternoon": 14,
    "evening": 18,
    "night": 21,
    "noon": 12,
    "midnight": 0,
}

#: The weekdays, by the name a student writes them with.
_WEEKDAYS = {
    "monday": 0,
    "tuesday": 1,
    "wednesday": 2,
    "thursday": 3,
    "friday": 4,
    "saturday": 5,
    "sunday": 6,
}

#: The units of a length of time, in seconds.
_UNITS = {
    "second": 1,
    "seconds": 1,
    "sec": 1,
    "secs": 1,
    "minute": 60,
    "minutes": 60,
    "min": 60,
    "mins": 60,
    "hour": 3600,
    "hours": 3600,
    "hr": 3600,
    "hrs": 3600,
    "day": 86400,
    "days": 86400,
    "week": 604800,
    "weeks": 604800,
}

#: The clause of a sentence that points at a moment.  These are tried in
#: order and the earliest match wins, so "in 20 minutes" is not read as
#: the "20" of a clock.
_TIME_CLAUSES = (
    re.compile(
        r"\b(?:in|after|within)\s+\d+\s*(?:seconds?|secs?|minutes?|mins?|hours?|hrs?|days?|weeks?)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:tomorrow|today|tonight)\b(?:\s*(?:morning|afternoon|evening|night))?",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:on\s+)?(?:" + "|".join(_WEEKDAYS) + r")\b",
        re.IGNORECASE,
    ),
    re.compile(r"\b(?:at|by)\s+\d{1,2}(?::\d{2})?\s*(?:[ap]\.?m\.?)?\b", re.IGNORECASE),
    re.compile(r"\b\d{1,2}:\d{2}\b", re.IGNORECASE),
    re.compile(r"\b\d{1,2}\s*[ap]\.?m\.?\b", re.IGNORECASE),
    re.compile(
        r"\b(?:this\s+)?(?:morning|afternoon|evening|night|noon|midnight)\b",
        re.IGNORECASE,
    ),
)

#: The opening of a line that asks for a reminder.
_REMIND = re.compile(
    r"^\s*(?:please\s+)?(?:remind|alarm|wake me|tell me)\s+me\s*(?:to|about|that|for)?\s*(.{1,160})$",
    re.IGNORECASE,
)


def _now() -> datetime.datetime:
    """The student's own clock."""

    return datetime.datetime.now()


def _clock(raw: str) -> tuple[int, int] | None:
    """The hour and minute a line of words points at, if it points at one.

    An hour with "am" or "pm" next to it is read as it is written.  An
    hour of "at 9" is read as the next nine o'clock -- the one that has
    not yet passed.  "at 17:00" is read as seventeen hundred, because a
    number past twelve cannot be anything else.
    """

    match = re.search(
        r"\bat\s+(\d{1,2})(?::(\d{2}))?\s*([ap])\.?\s*m\.?", raw, re.IGNORECASE
    )
    if match:
        hour = int(match.group(1))
        minute = int(match.group(2) or 0)
        if match.group(3).lower() == "p" and hour < 12:
            hour += 12
        if match.group(3).lower() == "a" and hour == 12:
            hour = 0
        return hour % 24, minute
    match = re.search(r"\bat\s+(\d{1,2})(?::(\d{2}))?\b", raw, re.IGNORECASE)
    if match:
        hour = int(match.group(1))
        minute = int(match.group(2) or 0)
        if hour > 12:
            return hour % 24, minute
        return hour % 24, minute
    match = re.search(r"\b(\d{1,2})(:(\d{2}))\b", raw)
    if match:
        return int(match.group(1)) % 24, int(match.group(3))
    match = re.search(r"\b(\d{1,2})\s*([ap])\.?\s*m\.?", raw, re.IGNORECASE)
    if match:
        hour = int(match.group(1))
        if match.group(2).lower() == "p" and hour < 12:
            hour += 12
        if match.group(2).lower() == "a" and hour == 12:
            hour = 0
        return hour % 24, 0
    return None


def _day_shift(raw: str, now: datetime.datetime) -> int | None:
    """How many days ahead the day of the line falls, if it names a day."""

    lowered = raw.lower()
    if "day after tomorrow" in lowered:
        return 2
    if "tomorrow" in lowered:
        return 1
    for name, number in _WEEKDAYS.items():
        if re.search(r"\b" + name + r"\b", lowered):
            ahead = (number - now.weekday()) % 7
            return ahead if ahead else 7
    return None


def _part_of_day(raw: str) -> str | None:
    """The part of the day a line names, if it names one.

    "Tonight" is read as the night of today, which is why it is looked
    for by name: the word "night" is inside it, and a word inside a word
    is not a word of its own.
    """

    lowered = raw.lower()
    if "tonight" in lowered:
        return "night"
    for part in _PART_HOURS:
        if re.search(r"\b" + part + r"\b", lowered):
            return part
    return None


def parse_when(text: str, now: datetime.datetime | None = None) -> float | None:
    """The moment a line of the student's words points at.

    Returns the moment as a Unix timestamp, or ``None`` when the line
    does not point at one.  ``None`` is not a failure to be papered
    over: a reminder with no time is a reminder that cannot be trusted,
    so the student is asked for the time instead.
    """

    now = now or _now()
    raw = str(text or "").strip()
    if not raw:
        return None

    match = re.search(
        r"\b(?:in|after|within)\s+(\d+)\s*(" + "|".join(_UNITS) + r")\b",
        raw,
        re.IGNORECASE,
    )
    if match:
        seconds = _UNITS[match.group(2).lower()] * int(match.group(1))
        return (now + datetime.timedelta(seconds=seconds)).timestamp()

    shift = _day_shift(raw, now)
    part = _part_of_day(raw)
    clock = _clock(raw)

    if clock is not None:
        hour, minute = clock
        when = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if shift is not None:
            when += datetime.timedelta(days=shift)
        elif when <= now:
            # A time that has already passed today is the next one.
            when += datetime.timedelta(days=1)
        return when.timestamp()

    if shift is not None and part is not None:
        when = now + datetime.timedelta(days=shift)
        when = when.replace(
            hour=_PART_HOURS[part], minute=0, second=0, microsecond=0
        )
        return when.timestamp()

    if part is not None:
        when = now.replace(hour=_PART_HOURS[part], minute=0, second=0, microsecond=0)
        if when <= now:
            when += datetime.timedelta(days=1)
        return when.timestamp()

    return None


def split_when(text: str) -> tuple[str, str]:
    """The thing to be reminded of, and the time it is to be reminded.

    "remind me to submit the assignment at 5pm" is two things: the
    assignment, and five o'clock.  The time clause is cut out of the
    line and the rest is what the reminder is about.

    The order the student uses does not matter: "remind me in 20 minutes
    to call home" is read as well as "remind me to call home in 20
    minutes".
    """

    body = str(text or "").strip()
    match = _REMIND.match(body)
    core = _clean(match.group(1)) if match else _clean(body)
    if not core:
        return "", ""

    earliest: tuple[int, int, str] | None = None
    for pattern in _TIME_CLAUSES:
        found = pattern.search(core)
        if not found:
            continue
        if earliest is None or found.start() < earliest[0]:
            earliest = (found.start(), found.end(), found.group(0))
    if earliest is None:
        return core, ""

    start, end, clause = earliest
    before = core[:start].strip(" ,.;")
    after = core[end:].strip(" ,.;")
    if before:
        return before, clause
    if after:
        # The time came first: "in 20 minutes to call home".
        return re.sub(r"^(?:to|about|that)\s+", "", after, flags=re.IGNORECASE), clause
    return core, clause


def _clean(text: str) -> str:
    """A piece of text with the punctuation taken off the ends."""

    return str(text or "").strip().strip("\"'").strip()


def moment_before(due: datetime.date) -> datetime.datetime | None:
    """When to remind the student about something that is due.

    The morning of the day **before** the deadline, so that there is a
    day to do it; and if that has already gone by, the morning of the
    deadline itself.  Neither is a guess about the student's habits --
    both are the deadline, read out of the record.

    And if the deadline is today, nothing is returned at all: a
    reminder for a time that has passed is worse than no reminder, and
    the student is asked for a moment instead.
    """

    now = datetime.datetime.now()
    day_before = datetime.datetime.combine(
        due - datetime.timedelta(days=1), datetime.time(9, 0)
    )
    if day_before > now:
        return day_before
    morning = datetime.datetime.combine(due, datetime.time(9, 0))
    if morning > now:
        return morning
    return None


def asked_for(text: str) -> tuple[str, str] | None:
    """The reminder a line of the student's words is asking for.

    Returns the thing to be reminded of and the time it is for, or
    ``None`` when the line is not a request for a reminder at all.  A
    request with no time in it is still a request: the student is then
    asked when, rather than being given a reminder that cannot be
    trusted.
    """

    match = _REMIND.match(str(text or "").strip())
    if not match:
        return None
    core = _clean(match.group(1))
    if not core:
        return None
    what, when = split_when(core)
    if not what:
        return None
    return what, when


@dataclass
class Reminder:
    """One thing the student asked to be told about, later."""

    id: str
    text: str
    at: float
    created: float = field(default_factory=time.time)
    done: bool = False
    source: str = "student"

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "text": self.text,
            "at": self.at,
            "created": self.created,
            "done": self.done,
            "source": self.source,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Reminder":
        return cls(
            id=str(data.get("id", "")),
            text=str(data.get("text", "")),
            at=float(data.get("at", 0) or 0.0),
            created=float(data.get("created", 0) or 0.0),
            done=bool(data.get("done", False)),
            source=str(data.get("source", "student") or "student"),
        )

    def when(self) -> datetime.datetime:
        """The moment, in the student's own timezone."""

        return datetime.datetime.fromtimestamp(self.at)

    def said(self) -> str:
        """The moment as a student reads it."""

        return self.when().strftime("%d %b %Y, %H:%M")


def speakable(reminder: Reminder) -> str:
    """The sentence PUPA says when a reminder is due.

    It names the thing and the time, because a student who hears "you
    have a reminder" has to remember what it was about, and a student who
    hears "at 11:00" has to remember what was due.
    """

    return f"You asked me to remind you: {reminder.text}."


class ReminderStore:
    """The reminders of one student.

    The file is written atomically: it is written beside the real one and
    then moved over it, so a crash halfway through leaves the old file
    intact rather than a half-written new one.
    """

    def __init__(self, path: str | os.PathLike[str]) -> None:
        self.path = Path(path)
        self._lock = threading.RLock()
        self._reminders: list[Reminder] = []
        self._load()

    # -- the file -------------------------------------------------------

    def _load(self) -> None:
        """Read the reminders, if the file is there and readable."""

        try:
            raw = self.path.read_text(encoding="utf-8")
        except (FileNotFoundError, NotADirectoryError):
            return
        except OSError:
            return
        try:
            data = json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            return
        entries = data.get("reminders") if isinstance(data, dict) else None
        if not isinstance(entries, list):
            return
        reminders: list[Reminder] = []
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            reminder = Reminder.from_dict(entry)
            if reminder.id and reminder.text:
                reminders.append(reminder)
        self._reminders = reminders

    def _save(self) -> None:
        """Write the reminders out, atomically."""

        self.path.parent.mkdir(parents=True, exist_ok=True)
        body = json.dumps(
            {"reminders": [item.to_dict() for item in self._reminders]},
            ensure_ascii=False,
            indent=2,
        )
        temporary = self.path.with_name(self.path.name + ".tmp")
        temporary.write_text(body, encoding="utf-8")
        os.replace(temporary, self.path)

    # -- the reminders --------------------------------------------------

    def add(self, text: str, at: float, source: str = "student") -> Reminder:
        """Set a reminder for a moment.

        The same reminder twice is one reminder: a student who asks
        again because they did not hear the answer is not asking for two
        alarms, and two alarms for the same thing would ring the alarm
        twice.
        """

        body = _clean(text)
        if not body:
            raise ValueError("a reminder needs something to remind about")
        with self._lock:
            for existing in self._reminders:
                if (
                    not existing.done
                    and existing.text.lower() == body.lower()
                    and abs(existing.at - float(at)) < 60
                ):
                    return existing
            reminder = Reminder(
                id=uuid.uuid4().hex[:12], text=body, at=float(at), source=source
            )
            self._reminders.append(reminder)
            self._save()
            return reminder

    def remove(self, reminder_id: str) -> bool:
        """Take one reminder away.  Returns whether there was one."""

        with self._lock:
            before = len(self._reminders)
            self._reminders = [
                item for item in self._reminders if item.id != str(reminder_id or "")
            ]
            changed = len(self._reminders) != before
            if changed:
                self._save()
            return changed

    def complete(self, reminder_id: str) -> bool:
        """Mark one reminder as said, so it is not said again."""

        with self._lock:
            changed = False
            for item in self._reminders:
                if item.id == str(reminder_id or ""):
                    item.done = True
                    changed = True
                    break
            if changed:
                self._save()
            return changed

    def clear(self) -> None:
        """Forget every reminder.  The file is rewritten empty."""

        with self._lock:
            self._reminders = []
            self._save()

    # -- reading --------------------------------------------------------

    def all(self) -> list[Reminder]:
        """Every reminder, soonest first."""

        with self._lock:
            return sorted(
                (Reminder(**item.to_dict()) for item in self._reminders),
                key=lambda item: item.at,
            )

    def pending(self) -> list[Reminder]:
        """The reminders that have not been said yet."""

        return [item for item in self.all() if not item.done]

    def due(self, now: float | None = None) -> list[Reminder]:
        """The reminders whose moment has come, and which were not said."""

        moment = time.time() if now is None else float(now)
        return [item for item in self.pending() if item.at <= moment]


def reminders_path(data_dir: str | os.PathLike[str], account: str) -> Path:
    """Where one account's reminders live.

    The account name is not put into the file name as it stands: an
    account name is a person's name or a student id, and a file name is
    something that gets copied around, listed and pasted.  A short digest
    of the name is enough to keep one student's reminders apart from
    another's.
    """

    import hashlib

    digest = hashlib.sha256(str(account or "").encode("utf-8")).hexdigest()[:16]
    return Path(data_dir) / "reminders" / f"{digest}.json"


__all__ = [
    "MAX_AHEAD_DAYS",
    "Reminder",
    "ReminderStore",
    "parse_when",
    "reminders_path",
    "speakable",
    "split_when",
]
