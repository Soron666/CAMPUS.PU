"""WhatsApp: two doors, and the honest one first.

Reading a WhatsApp group needs Meta's Business API and a business
account; there is no other way, and pretending otherwise would be a
lie about what this project can do.  So there are two doors:

* **The share door** (no configuration at all).  The assistant writes
  the message and the browser opens WhatsApp with the text ready, and
  the student chooses the group.  This works today, with no account,
  no token and no approval process.

* **The Cloud API door** (a Meta business account and a token).  With
  those set, the assistant can post to a group on its own and receive
  what is said there through a webhook, so a group can become a source
  the assistant reads.

The second door needs three things from the student and nothing from
anybody else: a phone number id, a permanent access token, and a
webhook they point at this service.  Until they are set, the interface
says so and the share door still works.
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any

GRAPH_VERSION = "v21.0"

#: The shape of a WhatsApp group identifier.
#:
#: WhatsApp gives every group an identifier that begins 120363, and
#: nothing else does: a phone number is at most fifteen digits and this
#: is eighteen.  The protocol sometimes leaves the ``@g.us`` off, and an
#: identifier that has lost its suffix looks like a phone number -- it is
#: still an identifier.
#:
#: **An identifier is not a name.**  A student cannot look one up, and
#: it says nothing about which class the message was about.  So it is
#: never shown to the student in place of a name.
_GROUP_ID = re.compile(r"^120363\d{9,}$")


def is_group_identifier(value: str) -> bool:
    """Is this a WhatsApp group identifier rather than a name?"""

    text = str(value or "").strip()
    if not text:
        return False
    if "@g.us" in text:
        text = text.split("@", 1)[0]
    return bool(_GROUP_ID.match(text))

#: The words that make a group **this university's**.
#:
#: A WhatsApp group is the university's when its name says so: "CSE401 --
#: Presidency University", "Presidency University CSE", "CSE-401 Fall-26".
#: The university's own name and its departments are what the name is made
#: of, and a group named after any of them is the university's group.
UNIVERSITY_WORDS: tuple[str, ...] = (
    "presidency",
    "pu cse",
    "cse",
    "computer science",
    "eee",
    "electrical",
    "civil",
    "bba",
    "mba",
    "matt",
    "mathematics",
    "math",
    "physics",
    "english",
    "law",
    "accounting",
    "management",
    "economics",
    "sociology",
    "bangla",
)

#: A course code, the way the university writes them.
COURSE_CODE = re.compile(r"\b([A-Za-z]{2,5})(\d{2,4})\b")

#: The prefixes the university's own course codes carry.  A message that
#: names "CSE401" is about this university's course; one that names
#: "WIN1234" is about something else.
COURSE_PREFIXES: tuple[str, ...] = (
    "cse", "eee", "mat", "phy", "eng", "bng", "ban", "che", "civ", "mgt",
    "acc", "soc", "bus", "law", "eco", "llm", "mth", "eng",
)


def is_university_group(name: str) -> bool:
    """Is this group one of this university's groups?

    The group's **name** is what says so.  A group named after the
    university or one of its departments is the university's group; a
    group named after anything else is somebody else's, and what is said
    in it is not evidence about this student's course.
    """

    lowered = (name or "").strip().lower()
    if not lowered:
        return False
    if "presidency" in lowered:
        return True
    return any(word in lowered for word in UNIVERSITY_WORDS)


def course_codes(text: str) -> list[str]:
    """The course codes a message names, upper-cased.

    Only the codes that carry one of the university's prefixes count: a
    message that says "WIN1234" is not about this university's course,
    however much it looks like a course code.
    """

    found: list[str] = []
    for prefix, number in COURSE_CODE.findall(text or ""):
        if prefix.lower() not in COURSE_PREFIXES:
            continue
        code = f"{prefix.upper()}{number}"
        if code not in found:
            found.append(code)
    return found


def is_university_message(
    message: dict[str, Any],
    *,
    known_codes: tuple[str, ...] = (),
    group_is_university: bool | None = None,
) -> bool:
    """Is this message the university's own business?

    Two things have to be true.  The message must come from a group that
    is the university's -- its **name** says so -- and it must name a
    **course code** of this university.  A group that is not the
    university's is somebody else's, and a message in the university's
    group that names no course is chatter: a photograph of a cat, a
    "good morning", a sticker.

    The codes the student is registered for are accepted as well as the
    university's own prefixes, so a course code this student takes is
    enough on its own.

    ``group_is_university`` is for the caller that has already decided
    it -- by the name, or by what the group talks about, which is the
    only thing there is to go by when the phone gives a group no name
    but its identifier.
    """

    group = str(message.get("group") or "")
    if group_is_university is None:
        group_is_university = is_university_group(group)
    if not group_is_university:
        return False
    text = str(message.get("text") or "")
    codes = course_codes(text)
    if known_codes:
        for code in codes:
            if code in {str(item).upper() for item in known_codes}:
                return True
    return bool(codes)


def group_names(groups: list[dict[str, Any]] | None) -> dict[str, str]:
    """The names of the groups, by their identifiers.

    A message that comes out of the phone's history carries the group's
    **identifier** and nothing else, and "120363430327722567@g.us" is not
    a name: a student cannot look that up, and it says nothing about
    which class the message was about.  The names the phone knows are in
    the group list, so the identifier is looked up there.

    **And a name is never an identifier.**  The phone does not always
    know the name of a group, and when it does not, the identifier was
    written down in its place -- so a list of groups could hold a
    column of numbers where the names of the student's groups should
    be.  An identifier is dropped here rather than passed on.
    """

    names: dict[str, str] = {}
    for group in groups or []:
        if not isinstance(group, dict):
            continue
        identifier = str(group.get("id") or "").strip()
        name = str(group.get("name") or "").strip()
        # A group whose name is its own identifier has not been named:
        # the phone did not say.  Writing the identifier down as the
        # name would put a column of numbers in front of the student.
        if is_group_identifier(name):
            name = ""
        if identifier and name:
            names[identifier] = name
    return names


def _the_name_of(identifier: str, names: dict[str, str] | None) -> str:
    """The name of the group with this identifier, when there is one.

    The identifier is looked up with and without its suffix, because
    the phone writes it both ways: "120363427483115102@g.us" in the
    group list and "120363427483115102" in a message that came through
    the live door.
    """

    if not identifier:
        return ""
    plain = identifier.split("@", 1)[0]
    for known, name in (names or {}).items():
        if known == identifier or known.split("@", 1)[0] == plain:
            if name and not is_group_identifier(name):
                return name
    return ""


def group_name(message: dict[str, Any], names: dict[str, str] | None = None) -> str:
    """The name of the group a message was sent in.

    A message that already carries the name keeps it -- the live messages
    do -- and a message that carries only the identifier is looked up in
    the names.  A message with neither is a one-to-one chat, and it is
    left as it is.

    **An identifier is never a name.**  The bridge could not read the
    name of some groups and wrote the identifier down in its place, and
    a student cannot read "120363427483115102": it says nothing about
    which class the message was about.  So an identifier is looked up,
    and when there is no name to be found there is **no name** -- which
    is better than a number.
    """

    group = str(message.get("group") or "").strip()
    identifier = str(message.get("group_id") or "").strip() or group
    if group and not is_group_identifier(group):
        return group
    # The bridge could not tell a group from a one-to-one chat, so it
    # wrote the group's identifier in the **sender's** place and left the
    # group itself empty.  The identifier is therefore looked up there
    # too, and the name of the group is found after all.
    if not identifier:
        sender = str(message.get("from") or "").strip()
        if is_group_identifier(sender):
            identifier = sender
    return _the_name_of(identifier, names)


def sender_name(message: dict[str, Any], default: str = "a contact") -> str:
    """The name of the person who sent a message.

    **A group identifier is not a person.**  The chat of a message in a
    group is the group itself, so when a message carried no name the
    identifier of the group was written down as the name of whoever sent
    it, and the student read "120363427483115102" as a person.

    So an identifier is never a name.  A message that came out of a
    group is from "someone in the group", and one that did not is from
    "a contact".

    **An identifier in the sender's place is itself the proof.**  The
    bridge could not tell a group from a one-to-one chat, so it wrote
    the group's identifier where the sender's name goes and left the
    group itself empty.  Such a message still came out of a group, so
    it is from "someone in the group" -- and never from "a contact",
    which would say the message was a private one.
    """

    sender = str(message.get("from") or "").strip()
    if sender and not is_group_identifier(sender):
        # A single dot is what the phone writes when a message is posted
        # under a group's own identity.  It is not a name, and a
        # student should not read a full stop where a person should be.
        if not any(character.isalnum() for character in sender):
            sender = ""
        else:
            return sender
    if is_group_identifier(sender):
        return "someone in the group"
    if str(message.get("group") or "").strip() or str(message.get("group_id") or "").strip():
        return "someone in the group"
    return default


def normalise(messages: list[dict[str, Any]], names: dict[str, str] | None = None) -> list[dict[str, Any]]:
    """The messages in the shape the record keeps them in.

    Both doors into the messages -- the refresher that collects them and
    the live reading that answers with them -- write the same shape, so
    that a message read live and a message kept are the same thing.  A
    message carries the **name** of its group, never its identifier: an
    identifier is not a name, and the student cannot look it up.
    """

    kept: list[dict[str, Any]] = []
    for message in messages or []:
        if not isinstance(message, dict):
            continue
        identifier = str(message.get("id") or "")
        # The group is a **name** or nothing at all.  A group that is an
        # identifier has not been named, and writing the identifier down
        # puts a column of numbers in front of the student.
        group = group_name(message, names)
        kept.append(
            {
                "id": identifier,
                "from": sender_name(message),
                "sender_id": str(message.get("sender_id") or ""),
                "group": group,
                "group_id": str(message.get("group_id") or ""),
                "text": str(message.get("text") or ""),
                "timestamp": str(message.get("timestamp") or ""),
                # "history" for a message the phone pushed from its
                # past, "live" for one that arrived just now.
                "kind": str(message.get("kind") or ""),
            }
        )
    return kept


def fill_sender_names(messages: list[dict[str, Any]]) -> None:
    """Give every message of a sender the name the sender is known by.

    The same person speaks in more than one place: a name arrives on
    one message and a placeholder -- "someone in the group", "a
    contact" -- on the next, because the phone gave the name once.
    The record keeps both messages, and the student reads a wall of
    "someone in the group" where a name would do.

    So the names are gathered by sender identifier and handed back to
    the messages that only carry a placeholder.  A message whose
    ``from`` is already a real name keeps it: a name is never
    overwritten by another name, and an identifier is never a name.
    """

    known: dict[str, str] = {}
    for message in messages or []:
        if not isinstance(message, dict):
            continue
        identifier = str(message.get("sender_id") or "").strip()
        name = str(message.get("from") or "").strip()
        if not identifier or not name or is_group_identifier(name):
            continue
        known.setdefault(identifier, name)
    for message in messages or []:
        if not isinstance(message, dict):
            continue
        identifier = str(message.get("sender_id") or "").strip()
        name = str(message.get("from") or "").strip()
        if not identifier or not name or is_group_identifier(name):
            continue
        if name in ("someone in the group", "a contact"):
            message["from"] = known.get(identifier, name)


def university_groups(
    messages: list[dict[str, Any]],
    *,
    known_codes: tuple[str, ...] = (),
    names: dict[str, str] | None = None,
) -> set[str]:
    """The groups that are this university's, by name or by what is said.

    The group's **name** is what says so, and it usually does.  But the
    phone does not always give the name of a group -- only its
    identifier -- and a group that is an identifier cannot be recognised
    as anybody's, so the messages of the university would never be shown
    and the university would look as if it had said nothing.

    What a group **talks about** says so as well: a group in which
    CSE401 is discussed is this university's CSE group, whatever the
    phone calls it.  The code has to be one of this university's own --
    a message that names "WIN1234" is about something else.

    The names the phone knows are used when they are given: an identifier
    that has a name behind it is read by that name, so a group that is
    this university's is recognised by the name the student knows.
    """

    groups: set[str] = set()
    by_group: dict[str, list[dict[str, Any]]] = {}
    for message in messages:
        key = group_name(message, names)
        by_group.setdefault(key, []).append(message)

    known = {str(item).upper() for item in known_codes}
    for name, group_messages in by_group.items():
        if not name:
            continue
        if is_university_group(name):
            groups.add(name)
            continue
        for message in group_messages:
            text = str(message.get("text") or "")
            codes = course_codes(text)
            if known and any(code in known for code in codes):
                groups.add(name)
                break
            if codes:
                groups.add(name)
                break
    return groups


class WhatsAppError(Exception):
    """Something went wrong talking to the WhatsApp Cloud API."""


def _media_of(message: dict[str, Any]) -> dict[str, Any]:
    """The file a message carries, if it carries one.

    Meta names the kind of the attachment and gives it an id; the file
    itself is fetched with :meth:`CloudApi.download_media`.  The
    caption of a picture is the text of the message, so it is kept as
    the text too.
    """

    for kind in ("image", "document", "audio", "video", "sticker"):
        part = message.get(kind)
        if not isinstance(part, dict):
            continue
        identifier = str(part.get("id") or "")
        if not identifier:
            continue
        return {
            "id": identifier,
            "kind": kind,
            "filename": str(part.get("filename") or part.get("caption") or ""),
            "mimetype": str(part.get("mimetype") or ""),
            "caption": str(part.get("caption") or ""),
        }
    return {}


def share_url(text: str, *, phone: str = "") -> str:
    """A link that opens WhatsApp with the text ready to send.

    With a phone number it opens that chat; without one it opens
    WhatsApp so the student can pick the group.
    """

    message = urllib.parse.quote((text or "").strip())
    if phone:
        # wa.me takes the digits only.  A "+" would make it a different
        # number, and the spaces and dashes would break the link.
        digits = "".join(character for character in phone if character.isdigit())
        return f"https://wa.me/{digits}?text={message}"
    return f"https://wa.me/?text={message}"


def invite_url(invite: str, *, text: str = "") -> str:
    """A group invite link, with an optional message."""

    invite = (invite or "").strip()
    if not invite:
        return ""
    if text:
        separator = "&" if "?" in invite else "?"
        return f"{invite}{separator}text={urllib.parse.quote(text)}"
    return invite


@dataclass
class CloudApi:
    """The WhatsApp Cloud API, with the student's own credentials."""

    phone_number_id: str
    access_token: str
    version: str = GRAPH_VERSION

    # -- sending --------------------------------------------------------

    def send_text(self, text: str, *, to: str = "") -> dict[str, Any]:
        """Send a message to a phone number, or to the business number."""

        if not self.access_token or not self.phone_number_id:
            raise WhatsAppError("WhatsApp is not connected yet")
        if not (text or "").strip():
            raise WhatsAppError("there is nothing to send")
        url = (
            f"https://graph.facebook.com/{self.version}/"
            f"{self.phone_number_id}/messages"
        )
        body: dict[str, Any] = {
            "messaging_product": "whatsapp",
            "type": "text",
            "text": {"body": text.strip()},
        }
        if to:
            body["to"] = "".join(
                character for character in to if character.isdigit() or character == "+"
            )
        request = urllib.request.Request(
            url,
            data=json.dumps(body).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {self.access_token}",
                "Content-Type": "application/json",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=25) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as error:
            detail = error.read().decode("utf-8", errors="replace")[:200]
            raise WhatsAppError(f"WhatsApp answered {error.code}: {detail}") from error
        except urllib.error.URLError as error:
            raise WhatsAppError(f"WhatsApp could not be reached: {error.reason}") from error

    # -- receiving ------------------------------------------------------

    def download_media(self, media_id: str) -> tuple[bytes, str, str]:
        """The file of a message: its bytes, the name it has and its type.

        Meta gives a link to the file and the link is followed.  The name
        comes from the link when there is one, and the type from the
        answer, so a file that arrives as "IMG-20261129-WA0007.jpg"
        keeps that name and not a name this module made up.
        """

        if not self.access_token:
            raise WhatsAppError("WhatsApp is not connected yet")
        if not str(media_id or "").strip():
            raise WhatsAppError("there is no file to download")

        request = urllib.request.Request(
            f"https://graph.facebook.com/{self.version}/{media_id}",
            headers={"Authorization": f"Bearer {self.access_token}"},
        )
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as error:
            detail = error.read().decode("utf-8", errors="replace")[:200]
            raise WhatsAppError(f"WhatsApp answered {error.code}: {detail}") from error
        except urllib.error.URLError as error:
            raise WhatsAppError(f"WhatsApp could not be reached: {error.reason}") from error

        link = str(payload.get("url") or "")
        if not link:
            raise WhatsAppError("WhatsApp did not give a link to the file")

        try:
            with urllib.request.urlopen(link, timeout=90) as response:
                data = response.read()
                mime = str(response.headers.get("Content-Type") or "")
                disposition = str(response.headers.get("Content-Disposition") or "")
        except urllib.error.HTTPError as error:
            raise WhatsAppError(f"the file could not be fetched: {error.code}") from error
        except urllib.error.URLError as error:
            raise WhatsAppError(f"the file could not be fetched: {error.reason}") from error

        name = ""
        match = re.search(r'filename="?([^";]+)"?', disposition)
        if match:
            name = match.group(1)
        if not name:
            name = link.split("/")[-1].split("?")[0]
        return data, name, mime.split(";")[0].strip()

    @staticmethod
    def verify_webhook(mode: str, token: str, challenge: str, expected: str) -> str:
        """Meta's webhook handshake.

        Meta calls the webhook once with a verification token.  The
        service has to answer with the challenge, and only if the token
        matches what the student configured.
        """

        if mode == "subscribe" and token and token == expected:
            return challenge
        raise WhatsAppError("the webhook verification did not match")

    @staticmethod
    def parse_incoming(payload: dict[str, Any]) -> list[dict[str, Any]]:
        """The messages in a webhook delivery."""

        messages: list[dict[str, Any]] = []
        for entry in payload.get("entry", []) or []:
            for change in entry.get("changes", []) or []:
                value = change.get("value") or {}
                for message in value.get("messages", []) or []:
                    text = (message.get("text") or {}).get("body", "")
                    # A message that carries a file is kept as well.  The
                    # university tells a student a great deal through
                    # files -- the exam notice is a PDF, the marks sheet
                    # is a spreadsheet -- and a delivery that carried
                    # only a file was dropped on the floor.
                    media = _media_of(message)
                    if not text and not media:
                        continue
                    kept = {
                        "from": message.get("from", ""),
                        "group": (message.get("context") or {}).get("id", ""),
                        "text": text,
                        "timestamp": message.get("timestamp", ""),
                    }
                    if media:
                        kept["media"] = media
                    messages.append(kept)
        return messages
