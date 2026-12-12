"""The class links a teacher sends in a message.

A teacher shares the sheet of the class, or the meeting of the class, or
the Zoom room of the class, and the student wants two things: to be
told when it happens, and to be able to ask for it afterwards and get
it in the chat.

So the links are found in the messages that arrive, kept with the
student's own record -- which is the memory they live in -- and
announced once, with the link inside the announcement so that the
notification can be clicked and the answer can be copied.

What is **not** here is a guess about what a link is for.  A link in a
message from a group of this university is a class link if it is a
sheet, a meeting or a Zoom room; a link to a physics paper is not a
class link, and it is left in the message where it was.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from .integrations.whatsapp import sender_name as _sender_name_of

#: The kinds of link a teacher sends for a class.
KINDS: tuple[str, ...] = ("sheet", "meet", "zoom", "doc")

#: What each kind is called, in the words a student would use.
LABELS: dict[str, str] = {
    "sheet": "the class sheet",
    "meet": "the class meeting",
    "zoom": "the Zoom meeting",
    "doc": "the class note",
}

#: How a link of each kind is opened, in the words that go in a button.
ACTIONS: dict[str, str] = {
    "sheet": "Open the sheet",
    "meet": "Join the meeting",
    "zoom": "Join the Zoom",
    "doc": "Open the note",
}

#: The links themselves.  Each pattern stops at the first character that
#: cannot be in a URL, so a link at the end of a sentence keeps its full
#: stop but a link in the middle of one does not swallow the words after
#: it.
_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "sheet",
        re.compile(
            r"https?://docs\.google\.com/spreadsheets/d/[A-Za-z0-9_-]+"
            r"(?:[^\s<>\"'\)\]]*)"
        ),
    ),
    (
        "meet",
        re.compile(
            r"https?://meet\.google\.com/[A-Za-z0-9_-]+(?:[^\s<>\"'\)\]]*)"
        ),
    ),
    (
        "zoom",
        re.compile(
            r"https?://[A-Za-z0-9.-]*zoom\.us/j/\d+(?:\?[^\s<>\"'\)\]]*)?"
        ),
    ),
    (
        "doc",
        re.compile(
            r"https?://docs\.google\.com/document/d/[A-Za-z0-9_-]+"
            r"(?:[^\s<>\"'\)\]]*)"
        ),
    ),
)

#: The trailing punctuation that is not part of a URL when a link is
#: written at the end of a sentence.
_TRAILING = ".,;:!?)"

#: How many links are kept for one account.  A teacher who posts the
#: same sheet every week does not fill the record with it, and a group
#: that posts twenty links in an hour does not push out the one from
#: yesterday.
LINK_LIMIT = 120


@dataclass
class ClassLink:
    """One class link, and where it came from."""

    kind: str
    url: str
    group: str = ""
    sender: str = ""
    message_id: str = ""
    timestamp: str = ""
    title: str = ""

    @property
    def label(self) -> str:
        """What this link is called."""

        return LABELS.get(self.kind, "the link")

    @property
    def action(self) -> str:
        """The words on the button that opens it."""

        return ACTIONS.get(self.kind, "Open the link")

    @property
    def key(self) -> str:
        """What makes this link the same link as another one.

        The address, without the tracking a service adds to it: a
        teacher who posts the same sheet twice with two different
        ``?usp=`` tails has posted one sheet.
        """

        url = self.url.split("?")[0].rstrip("/")
        return f"{self.kind}:{url}"

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "url": self.url,
            "group": self.group,
            "sender": self.sender,
            "message_id": self.message_id,
            "timestamp": self.timestamp,
            "title": self.title,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ClassLink":
        return cls(
            kind=str(data.get("kind") or ""),
            url=str(data.get("url") or ""),
            group=str(data.get("group") or ""),
            sender=str(data.get("sender") or ""),
            message_id=str(data.get("message_id") or ""),
            timestamp=str(data.get("timestamp") or ""),
            title=str(data.get("title") or ""),
        )


def _trim(url: str) -> str:
    """The URL without the punctuation that belongs to the sentence."""

    return url.rstrip(_TRAILING)


def find_links(text: str) -> list[tuple[str, str]]:
    """The class links in a piece of text.

    Each link is returned once, in the order it was written, as the
    kind and the address.
    """

    found: list[tuple[str, str]] = []
    seen: set[str] = set()
    for kind, pattern in _PATTERNS:
        for match in pattern.finditer(text or ""):
            url = _trim(match.group(0))
            if not url or url in seen:
                continue
            seen.add(url)
            found.append((kind, url))
    # The order they were written in, not the order of the patterns: a
    # message with a meeting before a sheet reads that way round.
    found.sort(key=lambda item: (text or "").find(item[1]))
    return found


def links_in(message: dict[str, Any]) -> list[ClassLink]:
    """The class links in one message."""

    text = str(message.get("text") or "")
    group = str(message.get("group") or "")
    sender = _sender_name_of(message, "")
    identifier = str(message.get("id") or "")
    stamp = str(message.get("timestamp") or "")
    return [
        ClassLink(
            kind=kind,
            url=url,
            group=group,
            sender=sender,
            message_id=identifier,
            timestamp=stamp,
        )
        for kind, url in find_links(text)
    ]


def keep(known: list[dict[str, Any]], found: list[ClassLink]) -> list[dict[str, Any]]:
    """The links of an account, with the new ones added.

    A link that is already there is left where it is: the first time a
    teacher posts a sheet is the time it matters, and a second copy of
    it would be a second announcement of the same news.
    """

    kept = [dict(item) for item in known if isinstance(item, dict) and item.get("url")]
    seen = {ClassLink.from_dict(item).key for item in kept}
    for link in found:
        if link.key in seen:
            continue
        seen.add(link.key)
        kept.append(link.to_dict())
    if len(kept) > LINK_LIMIT:
        kept = kept[-LINK_LIMIT:]
    return kept


def newest(links: list[dict[str, Any]], kind: str = "") -> list[dict[str, Any]]:
    """The links of a kind, newest first.

    The order is by the time the message carried, and not by the order
    they were kept in: a group that pushed its history first and then
    delivered a new sheet has the new sheet last, and the new sheet is
    the one the student wants.
    """

    chosen = [
        item
        for item in links
        if isinstance(item, dict) and item.get("url") and (not kind or item.get("kind") == kind)
    ]
    chosen.sort(key=lambda item: str(item.get("timestamp") or ""), reverse=True)
    return chosen


def passage(links: list[dict[str, Any]]) -> str:
    """The links as a passage the model can answer from.

    The address is written out in full, because a student who asks
    "what was the link for tomorrow's class?" wants the link and not a
    description of a link.
    """

    lines = ["The class links your teachers sent in their messages"]
    for item in newest(links):
        link = ClassLink.from_dict(item)
        who = link.group or link.sender or "a teacher"
        when = f" on {link.timestamp}" if link.timestamp else ""
        lines.append(f"- {link.label} from {who}{when}: {link.url}")
    return "\n".join(lines)


def announcement(link: ClassLink) -> Any:
    """The announcement for a link that has just arrived.

    It carries the address twice: once in the sentence, so that the
    text of the notification says what it is, and once as a link, so
    that the notification can be clicked and the message in the chat
    is a real link rather than a line of text.
    """

    from . import announce as announce_api

    who = link.group or link.sender or "a teacher"
    text = (
        f"{who} sent {link.label}: {link.url}\n\n"
        f"[{link.action}]({link.url})"
    )
    return announce_api.Announcement(
        kind="class_link",
        title="A class link has arrived",
        text=text,
        source="whatsapp",
        url=link.url,
    )


def announcement_url(announcement: Any) -> str:
    """The address inside an announcement, if it has one.

    The desktop notification needs the address to open, and the
    announcement is the thing that carries it.
    """

    text = str(getattr(announcement, "text", "") or "")
    match = re.search(r"\[[^\]]+\]\((https?://[^)]+)\)", text)
    return match.group(1) if match else ""
