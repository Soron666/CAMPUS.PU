"""Every item carries the address of the thing it is about.

The student asked for the notices to be clickable, and a notice that
cannot be opened is a notice the student has to go and look for.  So:

* a piece of classroom work carries the **classroom page** it is in --
  the course's own id is in the record, and the page the student is
  sent to is the page they already use;
* a message in a group carries the address of the **sheet or the
  meeting** that came with it, when it did.

The rule about what makes a group this university's is also moved into
one place: the commands read the same groups, and two lists of the same
words would drift apart.

Usage:
    python diagnostics/_patch_the_items_carry_their_links.py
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


def main() -> int:
    commands = ROOT / "campus_pu" / "commands.py"
    important = ROOT / "campus_pu" / "important.py"
    personal = ROOT / "campus_pu" / "personal.py"

    # -- one address for a classroom course --------------------------------
    splice(
        commands,
        '''def _classroom_url(work: dict[str, Any]) -> str:
    """The classroom page a piece of work is in.

    The course's own id is in the record, so the page the student is
    sent to is the page they already use.  A notice with no address is
    a notice the student has to go and look for.
    """

    course_id = str(work.get("course_id") or "").strip()
    if not course_id:
        return ""
    return f"https://classroom.google.com/c/{course_id}"''',
        '''def classroom_url(course_id: str) -> str:
    """The classroom page of one course.

    The course's own id is in the record, so the page the student is
    sent to is the page they already use.  A notice with no address is
    a notice the student has to go and look for.
    """

    identifier = str(course_id or "").strip()
    if not identifier:
        return ""
    return f"https://classroom.google.com/c/{identifier}"


def _classroom_url(work: dict[str, Any]) -> str:
    """The classroom page a piece of work is in."""

    return classroom_url(str(work.get("course_id") or ""))''',
        "the classroom page",
    )

    # -- one rule for what makes a group this university's ------------------
    splice(
        important,
        '''from .commands import as_date, is_assignment, state_is_unknown''',
        '''from .commands import as_date, classroom_url, is_assignment
from .commands import is_university_group, state_is_unknown''',
        "the group rule is read from the commands",
    )

    splice(
        important,
        '''#: The words that make a group a group of this university.  A message in
#: one of these groups is worth more than the same message in a group of
#: friends, because this is where the university actually speaks.
_UNIVERSITY_WORDS = (
    "presidency",
    "university",
    "pust",
    "department",
    "departmental",
    "batch",
    "semester",
    "sessional",
    "faculty",
    "cse",
    "eng",
    "mat",
    "eee",
    "mba",
    "bba",
    "law",
    "economics",
    "management",
    "accounts",
)

#: An item below this score is not worth the student's attention.''',
        '''#: An item below this score is not worth the student's attention.''',
        "the words are in one place",
    )

    splice(
        important,
        '''def is_university_group(name: str) -> bool:
    """Is this a group where this university speaks?"""

    folded = _fold(name)
    return any(word in folded for word in _UNIVERSITY_WORDS)


''',
        '''''',
        "the rule itself is read from the commands",
    )

    # -- a piece of work carries its classroom page -------------------------
    splice(
        important,
        '''                    when=due,
                    link=str(work.get("link") or ""),''',
        '''                    when=due,
                    link=str(work.get("link") or "")
                    or classroom_url(str(course.get("id") or "")),''',
        "the work carries the classroom page",
    )

    # -- a message carries the sheet or the meeting that came with it -------
    splice(
        important,
        '''def triage_whatsapp(
    messages: list[dict[str, Any]],
    groups: list[dict[str, Any]] | None = None,
) -> list[ImportantItem]:''',
        '''def triage_whatsapp(
    messages: list[dict[str, Any]],
    groups: list[dict[str, Any]] | None = None,
    links: list[dict[str, Any]] | None = None,
) -> list[ImportantItem]:''',
        "the messages are given the links",
    )

    splice(
        important,
        '''    names = _group_names_of(groups)

    found: list[ImportantItem] = []''',
        '''    names = _group_names_of(groups)

    # The address of the sheet or the meeting that came with a message.
    # That is the thing the student has to open, and a message that
    # carried one is the one worth opening.
    addresses: dict[str, str] = {}
    for link in links or []:
        if not isinstance(link, dict):
            continue
        address = str(link.get("url") or "").strip()
        message_id = str(link.get("message_id") or "").strip()
        if address and message_id:
            addresses.setdefault(message_id, address)

    found: list[ImportantItem] = []''',
        "the address of each message",
    )

    splice(
        important,
        '''                when=str(message.get("timestamp") or ""),
                link="",''',
        '''                when=str(message.get("timestamp") or ""),
                link=addresses.get(str(message.get("id") or ""), ""),''',
        "the message carries its sheet",
    )

    splice(
        important,
        '''def triage(
    courses: list[dict[str, Any]] | None = None,
    messages: list[dict[str, Any]] | None = None,
    groups: list[dict[str, Any]] | None = None,
    today: datetime.date | None = None,
) -> list[ImportantItem]:
    """Everything that matters, most important first."""

    found = triage_classroom(courses or [], today)
    found += triage_whatsapp(messages or [], groups or [])''',
        '''def triage(
    courses: list[dict[str, Any]] | None = None,
    messages: list[dict[str, Any]] | None = None,
    groups: list[dict[str, Any]] | None = None,
    today: datetime.date | None = None,
    links: list[dict[str, Any]] | None = None,
) -> list[ImportantItem]:
    """Everything that matters, most important first."""

    found = triage_classroom(courses or [], today)
    found += triage_whatsapp(messages or [], groups or [], links or [])''',
        "the triage is given the links",
    )

    # -- the triage is told about the links ---------------------------------
    splice(
        personal,
        '''            found = triage(records.courses, records.messages, records.groups)''',
        '''            found = triage(
                records.courses,
                records.messages,
                records.groups,
                links=records.class_links,
            )''',
        "the triage is told about the links",
    )

    print("done")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
