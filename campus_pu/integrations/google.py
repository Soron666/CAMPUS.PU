"""Google: Classroom, Calendar and Meet.

A student's coursework lives in Google Classroom and their classes meet
on Google Meet, so those are the two things the assistant needs from
Google.  Both need the student's own consent, so this module implements
the ordinary OAuth dance -- the student signs in with their Google
account, the assistant gets a token scoped to Classroom and Calendar,
and the student can revoke it at any time from the Google account
settings.

Nothing is scraped.  Every call below is a documented Google API call
with the token the student authorised, and every call is scoped to that
student's own data: their courses, their coursework, their calendar.

The OAuth client (an id and a secret) is the student's own, created in
the Google Cloud console for an "installed application".  Until they
enter it, this connector reports "not connected" rather than pretending.
"""

from __future__ import annotations

import json
import secrets
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any

AUTHORISE_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"

SCOPES = (
    "https://www.googleapis.com/auth/classroom.courses.readonly",
    "https://www.googleapis.com/auth/classroom.coursework.me.readonly",
    "https://www.googleapis.com/auth/classroom.profile.emails.readonly",
    "https://www.googleapis.com/auth/calendar.events",
    "https://www.googleapis.com/auth/calendar.readonly",
)

CLASSROOM_API = "https://classroom.googleapis.com/v1"
CALENDAR_API = "https://www.googleapis.com/calendar/v3"


class GoogleError(Exception):
    """Something went wrong talking to Google."""


@dataclass
class GoogleTokens:
    access_token: str
    refresh_token: str = ""
    expires_at: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "access_token": self.access_token,
            "refresh_token": self.refresh_token,
            "expires_at": self.expires_at,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "GoogleTokens":
        return cls(
            access_token=data.get("access_token", ""),
            refresh_token=data.get("refresh_token", ""),
            expires_at=float(data.get("expires_at", 0) or 0),
        )


# ----------------------------------------------------------------------
# OAuth
# ----------------------------------------------------------------------


def authorisation_url(
    *,
    client_id: str,
    redirect_uri: str,
    state: str,
    login_hint: str = "",
) -> str:
    """The URL the student opens to grant access.

    ``login_hint`` is the student's own Google address.  Google puts it
    in the sign-in box, so the student types their **password on
    Google's own page** and this application never sees it: Google does
    not allow any application to sign in to Classroom with a password,
    and the honest way to help the student is to make the one field
    they have to type smaller.
    """

    query = {
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": " ".join(SCOPES),
        "access_type": "offline",
        "prompt": "consent",
        "include_granted_scopes": "true",
        "state": state,
    }
    if login_hint.strip():
        query["login_hint"] = login_hint.strip()
    return f"{AUTHORISE_URL}?{urllib.parse.urlencode(query)}"


def exchange_code(
    *,
    code: str,
    client_id: str,
    client_secret: str,
    redirect_uri: str,
) -> GoogleTokens:
    """Trade the authorisation code for tokens."""

    payload = urllib.parse.urlencode(
        {
            "code": code,
            "client_id": client_id,
            "client_secret": client_secret,
            "redirect_uri": redirect_uri,
            "grant_type": "authorization_code",
        }
    ).encode("utf-8")
    request = urllib.request.Request(
        TOKEN_URL,
        data=payload,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            body = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")[:200]
        raise GoogleError(f"Google refused the authorisation: {detail}") from error
    except urllib.error.URLError as error:
        raise GoogleError(f"Google could not be reached: {error.reason}") from error

    import time

    return GoogleTokens(
        access_token=body.get("access_token", ""),
        refresh_token=body.get("refresh_token", ""),
        expires_at=time.time() + float(body.get("expires_in", 3600)),
    )


def refresh_tokens(
    tokens: GoogleTokens,
    *,
    client_id: str,
    client_secret: str,
) -> GoogleTokens:
    """Refresh an access token that has expired."""

    if not tokens.refresh_token:
        raise GoogleError("the Google connection needs to be granted again")
    payload = urllib.parse.urlencode(
        {
            "refresh_token": tokens.refresh_token,
            "client_id": client_id,
            "client_secret": client_secret,
            "grant_type": "refresh_token",
        }
    ).encode("utf-8")
    request = urllib.request.Request(
        TOKEN_URL,
        data=payload,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            body = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        raise GoogleError("Google refused to refresh the connection") from error
    except urllib.error.URLError as error:
        raise GoogleError(f"Google could not be reached: {error.reason}") from error

    import time

    return GoogleTokens(
        access_token=body.get("access_token", ""),
        refresh_token=tokens.refresh_token,
        expires_at=time.time() + float(body.get("expires_in", 3600)),
    )


# ----------------------------------------------------------------------
# API calls
# ----------------------------------------------------------------------


def _api_get(url: str, token: str, *, timeout: int = 25) -> dict[str, Any]:
    request = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")[:200]
        raise GoogleError(f"Google answered {error.code}: {detail}") from error
    except urllib.error.URLError as error:
        raise GoogleError(f"Google could not be reached: {error.reason}") from error


def _api_post(url: str, token: str, body: dict[str, Any], *, timeout: int = 25) -> dict[str, Any]:
    request = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")[:200]
        raise GoogleError(f"Google answered {error.code}: {detail}") from error
    except urllib.error.URLError as error:
        raise GoogleError(f"Google could not be reached: {error.reason}") from error


def courses(token: str) -> list[dict[str, Any]]:
    """The student's classrooms."""

    body = _api_get(f"{CLASSROOM_API}/courses", token)
    return [
        {
            "id": course.get("id", ""),
            "name": course.get("name", ""),
            "section": course.get("section", ""),
            "teacher": (course.get("teacherFolder") or {}).get("title", ""),
            "link": course.get("alternateLink", ""),
        }
        for course in body.get("courses", [])
    ]


def coursework(token: str, course_id: str) -> list[dict[str, Any]]:
    """The coursework of one classroom."""

    body = _api_get(f"{CLASSROOM_API}/courses/{course_id}/courseWork", token)
    items = []
    for work in body.get("courseWork", []):
        state = work.get("state", "")
        due = (work.get("due") or {}).get("date")
        items.append(
            {
                "title": work.get("title", ""),
                "type": (work.get("workType") or ""),
                "state": state,
                "due": due,
                "max_points": work.get("maxPoints"),
                "description": (work.get("description") or "")[:400],
                "link": work.get("alternateLink", ""),
            }
        )
    return items


def submissions(token: str, course_id: str) -> list[dict[str, Any]]:
    """The student's own submissions in one classroom."""

    body = _api_get(
        f"{CLASSROOM_API}/courses/{course_id}/studentSubmissions/me", token
    )
    items = []
    for submission in body.get("studentSubmissions", []):
        work = submission.get("courseWork") or {}
        state = (submission.get("state") or "")
        items.append(
            {
                "title": work.get("title", ""),
                "state": state,
                "assigned": (submission.get("assignedGrade") or {}).get("value"),
                "due": (work.get("due") or {}).get("date"),
            }
        )
    return items


def upcoming_events(token: str, *, max_results: int = 10) -> list[dict[str, Any]]:
    """The next events on the student's calendar, with their Meet links."""

    import time

    now = time.strftime("%Y-%m-%dT00:00:00Z", time.gmtime())
    url = (
        f"{CALENDAR_API}/calendars/primary/events"
        f"?orderBy=startTime&singleEvents=true&maxResults={max_results}"
        f"&timeMin={urllib.parse.quote(now)}"
    )
    body = _api_get(url, token)
    events = []
    for event in body.get("items", []):
        start = event.get("start", {}).get("dateTime", event.get("start", {}).get("date", ""))
        events.append(
            {
                "title": event.get("summary", "(no title)"),
                "start": start,
                "location": event.get("location", ""),
                "meet_link": _meet_link(event),
                "link": event.get("htmlLink", ""),
            }
        )
    return events


def _meet_link(event: dict[str, Any]) -> str:
    """The Meet link of a calendar event, if it has one."""

    conference = event.get("conferenceData") or {}
    for entry in conference.get("entryPoints", []) or []:
        if entry.get("entryPointType") == "video":
            return entry.get("uri", "")
    return ""


def create_meet_event(
    token: str,
    *,
    title: str,
    start: str,
    duration_minutes: int = 60,
    attendees: list[str] | None = None,
    description: str = "",
) -> dict[str, Any]:
    """Put a meeting on the student's calendar and get a Meet link for it.

    ``start`` is an ISO 8601 date and time, e.g.
    ``2026-03-09T10:00:00+06:00``.
    """

    end = _add_minutes(start, duration_minutes)
    body: dict[str, Any] = {
        "summary": title,
        "description": description,
        "start": {"dateTime": start},
        "end": {"dateTime": end},
        "conferenceData": {
            "createRequest": {
                "requestId": secrets.token_hex(8),
                "conferenceSolutionKey": {"type": "hangoutsMeet"},
            }
        },
        "conferenceDataVersion": 1,
    }
    if attendees:
        body["attendees"] = [{"email": email} for email in attendees]
    event = _api_post(
        f"{CALENDAR_API}/calendars/primary/events?conferenceDataVersion=1",
        token,
        body,
    )
    return {
        "title": event.get("summary", title),
        "start": (event.get("start") or {}).get("dateTime", start),
        "end": (event.get("end") or {}).get("dateTime", end),
        "meet_link": _meet_link(event),
        "link": event.get("htmlLink", ""),
    }


def _add_minutes(start: str, minutes: int) -> str:
    from datetime import datetime, timedelta

    try:
        moment = datetime.fromisoformat(start)
    except ValueError:
        moment = datetime.now()
    return (moment + timedelta(minutes=minutes)).isoformat()


def open_meet_url() -> str:
    """Where the browser goes to open Google Meet."""

    return "https://meet.google.com"
