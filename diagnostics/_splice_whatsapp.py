"""WhatsApp: the questions that never reached the phone.

The pipeline was there and the answers were good -- "any new message in
the CSE group?" came back with the group's own words -- but three
ordinary ways of asking did not reach it:

  * "any new messages?"      -- no topic, so it was a university
                                 question, and the web answered it;
  * "what is in my inbox?"   -- personal, but no topic, so nothing was
                                 read;
  * "what is in my group?"   -- a group of the university's, asked for
                                 by name.

"message", "messages", "chat", "chats", "inbox" and "unread" are now
words that mean **the student's own phone**, because there is no other
inbox in this application.  A question that says a message comes
*from the university* is still the university's question, and that one
exception is kept.
"""

from __future__ import annotations

import pathlib

PKG = pathlib.Path(__file__).resolve().parent.parent / "campus_pu"


def patch(name: str, old: str, new: str, marker: str) -> bool:
    path = PKG / name
    text = path.read_bytes().decode("utf-8")
    crlf = "\r\n" in text
    work = text.replace("\r\n", "\n")
    if marker in work:
        print("  already done:", name, marker)
        return False
    if work.count(old) != 1:
        print("  FAILED:", name, "the anchor was found", work.count(old), "times")
        return False
    work = work.replace(old, new)
    if crlf:
        work = work.replace("\n", "\r\n")
    path.write_bytes(work.encode("utf-8"))
    print("  patched:", name, marker)
    return True


TOPICS_OLD = """    "whatsapp": ("whatsapp", "group", "group chat", "send it to", "share it"),
}
"""

TOPICS_NEW = """    # A student says "messages", "chat" and "inbox" for their own phone
    # and does not say "WhatsApp": "any new messages?" and "what is in
    # my inbox?" read no topic at all, so the messages of their own
    # groups were never read and the question was answered from the
    # web -- which cannot hold a group's messages.  These are the
    # words, so the phone is read.
    "whatsapp": (
        "whatsapp", "group", "group chat", "send it to", "share it",
        "message", "messages", "chat", "chats", "inbox", "unread",
    ),
}
"""

PHRASES_OLD = """#: The names those services go by.
SERVICE_NAMES: tuple[str, ...] = (
    "whatsapp", "zoom", "classroom", "google classroom", "google drive",
)
"""

PHRASES_NEW = """#: The names those services go by.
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
"""

SERVICE_OLD = """    lowered = (question or "").lower()
    words = set(re.findall(r"[a-z]+", lowered))
    if "group" in words and words & {
        "message", "messages", "update", "updates", "latest", "new",
        "said", "say", "says", "post", "posted", "chat", "tell", "told",
    }:
        return True
"""

SERVICE_NEW = """    lowered = (question or "").lower()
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
"""

CAPABILITIES_OLD = """        Capability(
            "Your reminders",
            "Show my reminders",
            command="reminders",
        ),
"""

CAPABILITIES_NEW = """        Capability(
            "What your groups said",
            "What was said in the group?",
        ),
        Capability(
            "Your reminders",
            "Show my reminders",
            command="reminders",
        ),
"""


def main() -> int:
    made = 0
    made += patch("personal.py", TOPICS_OLD, TOPICS_NEW, "whatsapp-1")
    made += patch("personal.py", PHRASES_OLD, PHRASES_NEW, "whatsapp-2")
    made += patch("personal.py", SERVICE_OLD, SERVICE_NEW, "whatsapp-3")
    made += patch("capabilities.py", CAPABILITIES_OLD, CAPABILITIES_NEW, "whatsapp-4")
    print("patches made:", made)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
