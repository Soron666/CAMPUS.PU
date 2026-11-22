"""Zoom: putting a meeting on the calendar and opening it.

Two ways in, both with the student's own credentials:

* **Server-to-Server OAuth** -- a Zoom app in the student's account
  gives an account id, a client id and a client secret, and the service
  creates meetings with them.
* **A personal access token** -- one string, pasted into the settings
  panel, which is enough to create a meeting and to read the student's
  own meeting list.

Without either, the assistant can still *open* Zoom and hand the
student a meeting to join, and can write the agenda; it just cannot
create the meeting on Zoom's side.
"""

from __future__ import annotations

import base64
import json
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any

TOKEN_URL = "https://zoom.us/oauth/token"
API = "https://api.zoom.us/v2"


class ZoomError(Exception):
    """Something went wrong talking to Zoom."""


@dataclass
class ZoomCredentials:
    """Either a token, or an account id with a client id and secret."""

    access_token: str = ""
    account_id: str = ""
    client_id: str = ""
    client_secret: str = ""

    def configured(self) -> bool:
        return bool(self.access_token) or bool(
            self.account_id and self.client_id and self.client_secret
        )

    def token(self) -> str:
        """A token to call the API with, refreshing it if need be."""

        if self.access_token:
            return self.access_token
        if not (self.account_id and self.client_id and self.client_secret):
            raise ZoomError("Zoom is not connected yet")
        payload = urllib.parse.urlencode(
            {
                "grant_type": "account_credentials",
                "account_id": self.account_id,
            }
        ).encode("utf-8")
        request = urllib.request.Request(
            TOKEN_URL,
            data=payload,
            headers={
                "Content-Type": "application/x-www-form-urlencoded",
                "Authorization": "Basic "
                + base64.b64encode(
                    f"{self.client_id}:{self.client_secret}".encode("utf-8")
                ).decode("ascii"),
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=25) as response:
                body = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as error:
            raise ZoomError("Zoom refused the application credentials") from error
        except urllib.error.URLError as error:
            raise ZoomError(f"Zoom could not be reached: {error.reason}") from error
        return body.get("access_token", "")


def _call(method: str, path: str, token: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
    url = f"{API}{path}"
    data = json.dumps(body).encode("utf-8") if body is not None else None
    request = urllib.request.Request(
        url,
        data=data,
        method=method,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=25) as response:
            raw = response.read().decode("utf-8")
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")[:200]
        raise ZoomError(f"Zoom answered {error.code}: {detail}") from error
    except urllib.error.URLError as error:
        raise ZoomError(f"Zoom could not be reached: {error.reason}") from error


def create_meeting(
    credentials: ZoomCredentials,
    *,
    topic: str,
    start_time: str = "",
    duration_minutes: int = 60,
    agenda: str = "",
) -> dict[str, Any]:
    """Create a meeting on Zoom and return its join details."""

    if not credentials.configured():
        raise ZoomError("Zoom is not connected yet")
    body: dict[str, Any] = {
        "topic": topic or "CAMPUS.PU meeting",
        "type": 2,
        "duration": duration_minutes,
        "agenda": agenda,
        "settings": {
            "join_before_host": False,
            "waiting_room": True,
            "mute_upon_entry": True,
        },
    }
    if start_time:
        body["start_time"] = start_time
    meeting = _call("POST", "/users/me/meetings", credentials.token(), body)
    return {
        "id": str(meeting.get("id", "")),
        "topic": meeting.get("topic", topic),
        "start": meeting.get("start_time", start_time),
        "join_url": meeting.get("join_url", ""),
        "start_url": meeting.get("start_url", ""),
        "password": meeting.get("password", ""),
    }


def list_meetings(credentials: ZoomCredentials, *, user_id: str = "me") -> list[dict[str, Any]]:
    """The meetings on the student's own Zoom account."""

    if not credentials.configured():
        raise ZoomError("Zoom is not connected yet")
    body = _call("GET", f"/users/{user_id}/meetings?page_size=30", credentials.token())
    return [
        {
            "id": str(meeting.get("id", "")),
            "topic": meeting.get("topic", ""),
            "start": meeting.get("start_time", ""),
            "join_url": meeting.get("join_url", ""),
        }
        for meeting in body.get("meetings", [])
    ]


def join_url(meeting_id: str) -> str:
    """The web link for a meeting."""

    return f"https://zoom.us/j/{meeting_id}"


def desktop_join_url(meeting_id: str, password: str = "") -> str:
    """The desktop-app link for a meeting."""

    query = {"confno": meeting_id}
    if password:
        query["pwd"] = password
    return "zoommtg://zoom.us/join?" + urllib.parse.urlencode(query)


def open_zoom_url() -> str:
    """Where the browser goes to open Zoom."""

    return "https://zoom.us"
