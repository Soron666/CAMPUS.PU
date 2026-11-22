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
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any

GRAPH_VERSION = "v21.0"


class WhatsAppError(Exception):
    """Something went wrong talking to the WhatsApp Cloud API."""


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
                    if not text:
                        continue
                    messages.append(
                        {
                            "from": message.get("from", ""),
                            "group": (message.get("context") or {}).get("id", ""),
                            "text": text,
                            "timestamp": message.get("timestamp", ""),
                        }
                    )
        return messages
