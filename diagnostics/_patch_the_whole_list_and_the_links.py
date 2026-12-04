"""The whole list is one command, and every line of it can be opened.

The student read the list of what matters, saw "...and 25 more", and asked
to see all of it.  PUPA answered with the refusal that says the question
is outside what this assistant is for, because "show all" names nothing
of the university and nothing of the record.

So the list is made whole in three ways:

* a **show all** command that answers with every item, each one with the
  address of the thing it is about -- the classroom page the work is in,
  or the sheet the teacher posted;
* the preview says how to ask for the rest;
* the **notices** carry an address too, and say *what* arrived instead of
  only how many.

The messages are also put in the order that matters: the groups of this
university first, and the group of a link by its name and not by the
identifier the phone wrote it with.

Usage:
    python diagnostics/_patch_the_whole_list_and_the_links.py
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


UNIVERSITY_RULE = '''#: The words that make a group a group of this university.  A message in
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


def is_university_group(name: str) -> bool:
    """Is this a group where this university speaks?"""

    folded = re.sub(r"\\s+", " ", str(name or "").lower())
    return any(word in folded for word in _UNIVERSITY_WORDS)


'''

HELPERS = '''def _classroom_url(work: dict[str, Any]) -> str:
    """The classroom page a piece of work is in.

    The course's own id is in the record, so the page the student is
    sent to is the page they already use.  A notice with no address is
    a notice the student has to go and look for.
    """

    course_id = str(work.get("course_id") or "").strip()
    if not course_id:
        return ""
    return f"https://classroom.google.com/c/{course_id}"


def _the_newest_message(records: Records) -> str:
    """The newest message of a group, in one sentence.

    "3 unread messages in your WhatsApp groups" says that something
    happened and not what.  The one line of the newest message is what
    makes the notice worth reading.
    """

    messages = [
        message
        for message in records.messages
        if str(message.get("group") or "").strip()
        and str(message.get("text") or "").strip()
    ]
    if not messages:
        return ""
    newest = max(messages, key=lambda message: str(message.get("timestamp") or ""))
    group = str(newest.get("group") or "").strip()
    who = str(newest.get("from") or "a contact").strip()
    text = " ".join(str(newest.get("text") or "").split())[:140]
    where = f" in {group}" if group else ""
    return f'The newest: {who}{where} wrote "{text}".'


def _newest_link_url(records: Records) -> str:
    """The address of the newest sheet or meeting the groups sent."""

    links = [
        link for link in records.class_links if str(link.get("url") or "").strip()
    ]
    if not links:
        return ""
    newest = max(links, key=lambda link: str(link.get("timestamp") or ""))
    return str(newest.get("url") or "").strip()


'''


def main() -> int:
    commands = ROOT / "campus_pu" / "commands.py"

    # -- the group rule, and the names of the groups ------------------------
    splice(
        commands,
        """import datetime
import re
from dataclasses import dataclass, field
from typing import Any, Callable
""",
        """import datetime
import re
from dataclasses import dataclass, field
from typing import Any, Callable

from .integrations.whatsapp import group_name as _group_name_of
from .integrations.whatsapp import group_names as _group_names_of
""",
        "the group names are read here",
    )

    splice(
        commands,
        '''@dataclass
class Records:''',
        UNIVERSITY_RULE + '''@dataclass
class Records:''',
        "the university group rule",
    )

    # -- the messages: the university's groups first ------------------------
    splice(
        commands,
        '''    ordered = sorted(
        messages, key=lambda message: str(message.get("timestamp") or ""), reverse=True
    )
    lines: list[str] = []''',
        '''    ordered = sorted(
        messages, key=lambda message: str(message.get("timestamp") or ""), reverse=True
    )
    # The groups of this university come first.  A message in one of them
    # is what the student is missing, and a message in a group of friends
    # is not, even when it is newer.  The sort is stable, so the newest
    # messages are still the newest within each of the two.
    ordered.sort(
        key=lambda message: 0
        if is_university_group(str(message.get("group") or ""))
        else 1
    )
    lines: list[str] = []''',
        "the university's groups first",
    )

    # -- the links: the name of the group, not its identifier ---------------
    splice(
        commands,
        '''    lines: list[str] = []
    for link in ordered[:limit]:
        kind = str(link.get("kind") or "link").strip()
        address = str(link.get("url") or "").strip()
        group = str(link.get("group") or "").strip()''',
        '''    # The group a link came in is sometimes only its identifier, and
    # "120363410108310459@g.us" is not a name the student can look up.
    names = _group_names_of(records.groups)
    lines: list[str] = []
    for link in ordered[:limit]:
        kind = str(link.get("kind") or "link").strip()
        address = str(link.get("url") or "").strip()
        group = _group_name_of({"group": str(link.get("group") or "")}, names)''',
        "the group by its name",
    )

    # -- the files: the ones that were read, and the count of the rest ------
    splice(
        commands,
        '''    files = [item for item in records.media if str(item.get("name") or "").strip()]
    lines: list[str] = []
    for item in files[-limit:]:
        name = str(item.get("name") or "").strip()
        note = str(item.get("note") or "").strip()
        text = " ".join(str(item.get("text") or "").split())
        line = f"- **{name}**"
        if note:
            line += f" -- {note}"
        elif text:
            line += f" -- {text[:160]}"
        lines.append(line)
    return lines''',
        '''    files = [item for item in records.media if str(item.get("name") or "").strip()]
    # A file that could be read is a notice: the first of its words are
    # what it says.  A file that could not be read -- a video, a voice
    # note -- is kept as it arrived, and there are no words in it, so it
    # is counted and not listed.
    readable = [item for item in files if str(item.get("text") or "").strip()]
    unreadable = [item for item in files if not str(item.get("text") or "").strip()]
    lines: list[str] = []
    for item in readable[-limit:]:
        name = str(item.get("name") or "").strip()
        text = " ".join(str(item.get("text") or "").split())
        lines.append(f"- **{name}** -- {text[:160]}")
    if unreadable:
        lines.append(
            f"- and {len(unreadable)} more file(s) came in that I could not read "
            "(a video or a voice note)."
        )
    return lines''',
        "the files that were read",
    )

    # -- the addresses ------------------------------------------------------
    splice(
        commands,
        '''def _missing(records: Records) -> CommandResult:''',
        HELPERS + '''def _missing(records: Records) -> CommandResult:''',
        "the addresses",
    )

    # -- the preview says how to ask for the rest ---------------------------
    splice(
        commands,
        '''    more = "" if len(items) <= 8 else f"\\n\\n...and {len(items) - 8} more."''',
        '''    more = ""
    if len(items) > 8:
        more = (
            f"\\n\\n...and {len(items) - 8} more. Say **show all** to see every "
            "one of them."
        )''',
        "the preview says how to ask for the rest",
    )

    # -- the whole list -----------------------------------------------------
    splice(
        commands,
        '''def _chats(records: Records) -> CommandResult:''',
        '''def _important_full(records: Records) -> CommandResult:
    """Every thing worth the student's attention, with the way to open it.

    The list of eight is a preview.  A student who says "show all" wants
    the whole of it, and every line carries the address of the thing it
    is about -- the classroom page the work is in, or the sheet the
    teacher posted -- because a line the student cannot open is a line
    the student has to go and look for.
    """

    items = records.important
    if not items:
        return _important(records)
    lines = []
    for item in items:
        title = str(item.get("title", "") or "")
        why = str(item.get("why", "") or "")
        source = str(item.get("source", "") or "")
        link = str(item.get("link", "") or "")
        head = f"- **{title}**"
        if why:
            head += f" — {why}"
        if source:
            head += f" _(from {source})_"
        if link:
            head += f" — [open it]({link})"
        lines.append(head)
    return CommandResult(
        "Everything that matters right now",
        f"These are all {len(items)} things worth your attention:\\n\\n"
        + "\\n".join(lines),
        source="Google Classroom and WhatsApp",
    )


def _chats(records: Records) -> CommandResult:''',
        "the whole list",
    )

    # -- the command --------------------------------------------------------
    splice(
        commands,
        '''        description="The pages you went to the web for, and where they were.",
        run=_looked_up,
    ),
)''',
        '''        description="The pages you went to the web for, and where they were.",
        run=_looked_up,
    ),
    Command(
        name="show_all",
        title="Everything that matters",
        button="Show all",
        phrases=(
            "show all",
            "show everything",
            "show me all",
            "show me everything",
            "see all",
            "see everything",
            "show the rest",
            "show me the rest",
            "list everything",
            "everything that matters",
        ),
        description="The whole list, and not only the first eight of it.",
        run=_important_full,
    ),
)''',
        "the show all command",
    )

    # -- the notices carry an address, and say what arrived ----------------
    splice(
        commands,
        '''    previous = previous or {}
    first_look = not previous
    known = dict(previous.get("assignments") or {})
    known_unread = int(previous.get("unread") or 0)

    found: list[dict[str, str]] = []
    current: dict[str, str] = {}''',
        '''    previous = previous or {}
    first_look = not previous
    known = dict(previous.get("assignments") or {})
    known_unread = int(previous.get("unread") or 0)
    known_media = {str(name) for name in (previous.get("media") or [])}

    found: list[dict[str, str]] = []
    current: dict[str, str] = {}
    current_media: list[str] = []''',
        "the files that were told about",
    )

    splice(
        commands,
        '''            found.append(
                {
                    "kind": "deadline",
                    "title": f"{course} — {title}",
                    "text": f"is due {when} and has not been turned in.",
                }
            )
        elif not first_look:
            found.append(
                {
                    "kind": "new",
                    "title": f"{course} — {title}",
                    "text": f"is new, and is due {_nice_date(work.get('due', ''))}.",
                }
            )''',
        '''            found.append(
                {
                    "kind": "deadline",
                    "title": f"{course} — {title}",
                    "text": f"is due {when} and has not been turned in.",
                    "url": _classroom_url(work),
                }
            )
        elif not first_look:
            found.append(
                {
                    "kind": "new",
                    "title": f"{course} — {title}",
                    "text": f"is new, and is due {_nice_date(work.get('due', ''))}.",
                    "url": _classroom_url(work),
                }
            )''',
        "the work carries its classroom page",
    )

    splice(
        commands,
        '''    unread = _unread_total(records)
    if unread > known_unread:
        found.append(
            {
                "kind": "messages",
                "title": f"{unread} unread message" + ("" if unread == 1 else "s"),
                "text": "in your WhatsApp groups.",
            }
        )

    return found, {"assignments": current, "unread": unread}''',
        '''    # A file that arrived is a notice too.  The student is told what
    # it is, and not only that a number went up.
    for item in records.media:
        name = str(item.get("name") or "").strip()
        if not name:
            continue
        current_media.append(name)
        if name in known_media:
            continue
        if first_look:
            # Everything in the account is new at the first look, and a
            # student told about every file they already knew about
            # would be told nothing at all.
            continue
        note = str(item.get("note") or "").strip()
        text = " ".join(str(item.get("text") or "").split())
        detail = text[:160] if text else note
        found.append(
            {
                "kind": "file",
                "title": "A new file came to your phone",
                "text": f"{name} -- {detail}" if detail else name,
                "url": "",
            }
        )

    unread = _unread_total(records)
    if unread > known_unread:
        newest = _the_newest_message(records)
        text = "in your WhatsApp groups."
        if newest:
            text = text + " " + newest
        found.append(
            {
                "kind": "messages",
                "title": f"{unread} unread message" + ("" if unread == 1 else "s"),
                "text": text,
                "url": _newest_link_url(records),
            }
        )

    return found, {
        "assignments": current,
        "unread": unread,
        "media": current_media,
    }''',
        "the notices say what arrived",
    )

    print("done")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
