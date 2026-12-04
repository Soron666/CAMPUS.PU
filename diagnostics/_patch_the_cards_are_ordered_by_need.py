"""The cards are ordered by what the student needs now.

The list under "What matters right now" was ordered by the **score**,
and the score is a sum of named weights: a message that mentions an
exam is worth seven, a message in a group of this university is worth
four.  So a message from last month about marks sat at the top of the
list, above the assignment that is due tomorrow, because it said the
word "exam" and nothing else did.

But the score says whether a thing matters **at all**.  What the
student needs **now** is the clock: work that is due today, and
messages that arrived this morning.  So there is a second number -- the
**need** -- and the list is ordered by it.

The two ladders are interleaved on purpose, so that an action needed
today outranks information, and information from today outranks work
that is due next week:

    work due today          90        a message from this hour   70
    work due tomorrow       80        a message from today       55
    work due in three days  65        a message from yesterday   40
    work due this week      45        a message from last week   25
    work due this month     25        a message from last month  10
    work due later          15
    work with no date       10
    work past its date     100

Usage:
    python diagnostics/_patch_the_cards_are_ordered_by_need.py
"""

from __future__ import annotations

import pathlib
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = pathlib.Path(__file__).resolve().parents[1]


def splice(path: pathlib.Path, old: str, new: str, marker: str) -> None:
    """Put ``new`` in place of ``old``, keeping the file's own line endings."""

    raw = path.read_bytes()
    eol = b"\r\n" if b"\r\n" in raw else b"\n"
    old_bytes = old.replace("\n", eol.decode()).encode("utf-8")
    new_bytes = new.replace("\n", eol.decode()).encode("utf-8")
    if old_bytes not in raw:
        if new_bytes in raw:
            print(f"  already done: {path.name} ({marker})")
            return
        raise SystemExit(f"the text to replace is not in {path.name} ({marker})")
    if raw.count(old_bytes) > 1:
        raise SystemExit(f"the text to replace is not unique in {path.name} ({marker})")
    path.write_bytes(raw.replace(old_bytes, new_bytes, 1))
    print(f"  patched: {path.name} ({marker})")


NEEDS = '''#: How much a thing is needed now, when the clock says so.
#:
#: The score says whether a thing matters **at all** -- the words in it.
#: The need says whether it matters **now**: what is due today outranks
#: what is due next month, and what arrived an hour ago outranks what
#: arrived last month.  The two ladders are interleaved on purpose, so
#: that an action needed today outranks information, and information
#: from today outranks work that is due next week.
NEED_OVERDUE = 100
NEED_TODAY = 90
NEED_TOMORROW = 80
NEED_THREE_DAYS = 65
NEED_WEEK = 45
NEED_MONTH = 25
NEED_LATER = 15
NEED_ANYTIME = 10

NEED_JUST_NOW = 70
NEED_TODAY_MESSAGE = 55
NEED_THREE_DAYS_MESSAGE = 40
NEED_WEEK_MESSAGE = 25
NEED_OLD_MESSAGE = 10


def _need_of_a_work(date: datetime.date | None, now: datetime.date) -> int:
    """How much this piece of work is needed now.

    The clock is the answer, and the clock is the student's own.  Work
    that is past its due date is the most needed thing there is, and
    work that is due in a month is barely needed at all.
    """

    if date is None:
        return NEED_ANYTIME
    days = (date - now).days
    if days < 0:
        return NEED_OVERDUE
    if days == 0:
        return NEED_TODAY
    if days == 1:
        return NEED_TOMORROW
    if days <= 3:
        return NEED_THREE_DAYS
    if days <= 7:
        return NEED_WEEK
    if days <= 30:
        return NEED_MONTH
    return NEED_LATER


def _moment_of(timestamp: str) -> datetime.datetime | None:
    """When a message was sent, when it says.

    The phone writes the time in UTC and the student's own clock is
    theirs, so the two are compared as moments and not as clock faces.
    """

    text = str(timestamp or "").strip()
    if not text:
        return None
    try:
        moment = datetime.datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=datetime.timezone.utc)
    return moment


def _need_of_a_message(timestamp: str, now: datetime.datetime) -> int:
    """How much this message is needed now.

    A message that arrived an hour ago is about what is happening now;
    one that arrived last month is about what happened then.
    """

    moment = _moment_of(timestamp)
    if moment is None:
        return NEED_OLD_MESSAGE
    hours = (now - moment).total_seconds() / 3600.0
    if hours < 2:
        return NEED_JUST_NOW
    if hours < 24:
        return NEED_TODAY_MESSAGE
    if hours < 72:
        return NEED_THREE_DAYS_MESSAGE
    if hours < 168:
        return NEED_WEEK_MESSAGE
    return NEED_OLD_MESSAGE


'''


def main() -> int:
    important = ROOT / "campus_pu" / "important.py"

    splice(
        important,
        '''#: How much of a message is kept in the list.
_DETAIL_CHARS = 220''',
        '''#: How much of a message is kept in the list.
_DETAIL_CHARS = 220

''' + NEEDS,
        "the need ladders",
    )

    splice(
        important,
        '''    score: int = 0
    when: str = ""''',
        '''    score: int = 0
    #: How much this is needed **now**, as the clock says it.  The score
    #: says whether it matters at all; the need says whether it matters
    #: today.
    need: int = 0
    when: str = ""''',
        "the item carries the need",
    )

    splice(
        important,
        '''            "score": self.score,
            "when": self.when,''',
        '''            "score": self.score,
            "need": self.need,
            "when": self.when,''',
        "the need is sent to the page",
    )

    # -- the classroom work: the clock is the need --------------------------
    splice(
        important,
        '''                    why=" and ".join(reasons) if reasons else "it was read from your classroom",
                    score=score,
                    when=due,''',
        '''                    why=" and ".join(reasons) if reasons else "it was read from your classroom",
                    score=score,
                    need=0 if _turned_in(work) else _need_of_a_work(date, now),
                    when=due,''',
        "the work is needed by its due date",
    )

    # -- the message: how long ago it arrived ------------------------------
    splice(
        important,
        '''    found: list[ImportantItem] = []
    for message in messages or []:
        text = str(message.get("text") or "").strip()''',
        '''    now = datetime.datetime.now(datetime.timezone.utc)

    found: list[ImportantItem] = []
    for message in messages or []:
        text = str(message.get("text") or "").strip()''',
        "the clock is read once",
    )

    splice(
        important,
        '''                why=" and ".join(reasons) if reasons else "it was read from your groups",
                score=score,
                when=str(message.get("timestamp") or ""),''',
        '''                why=" and ".join(reasons) if reasons else "it was read from your groups",
                score=score,
                need=_need_of_a_message(str(message.get("timestamp") or ""), now),
                when=str(message.get("timestamp") or ""),''',
        "the message is needed by its age",
    )

    # -- and the list is ordered by the need --------------------------------
    splice(
        important,
        '''    found = triage_classroom(courses or [], today)
    found += triage_whatsapp(messages or [], groups or [], links or [])
    found.sort(key=lambda item: (-item.score, item.title))
    return found''',
        '''    found = triage_classroom(courses or [], today)
    found += triage_whatsapp(messages or [], groups or [], links or [])
    # What the student needs now comes first, and the score says what is
    # worth saying at all: a message from last month about marks is not
    # ahead of the assignment that is due tomorrow.
    found.sort(key=lambda item: (-item.need, -item.score, item.title))
    return found''',
        "the list is ordered by the need",
    )

    print("done")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
