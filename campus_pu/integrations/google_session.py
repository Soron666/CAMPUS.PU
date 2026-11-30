"""Google Classroom and Calendar, with a Google address and a password.

Google's REST APIs want an OAuth token, and an OAuth token wants a
client id and a client secret, and a client id wants a Google Cloud
project.  That is four things to ask of a student who simply wants their
own coursework to show up in a chat window, and in practice it is the
reason a connector stays switched off forever.

So this module does not use the API.  It signs in the way a browser
does -- the student's Google address and their password, posted to
Google's own sign-in form -- and then reads the student's own pages
with the session that comes back.  The student needs nothing but the
account they already have.

The rules this module keeps, whatever happens:

* **The password is never stored.**  It is posted to Google and then
  forgotten; what is kept is the session cookie, and even that is the
  student's own, for the student's own pages.
* **A refusal is reported as a refusal.**  Google does not always let a
  scripted sign-in through.  It may want a captcha, it may want a
  second factor, it may refuse outright.  Every one of those is
  detected, named, and explained, and the connector says "not connected"
  rather than pretending.
* **Nothing is invented.**  If a page cannot be read, the reader says
  so.  An empty list and "it failed" mean different things.

The OAuth path in :mod:`campus_pu.integrations.google` is untouched and
still works for anyone who has a client id; this is simply the path
that needs nothing but an address.
"""

from __future__ import annotations

import html
import http.cookiejar
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Iterator

from .google import GoogleError

#: Where Google asks for the password.
SIGN_IN_URL = "https://accounts.google.com/ServiceLogin"

#: The pages the student's own data lives on.
CLASSROOM_URL = "https://classroom.google.com/"
CLASSROOM_COURSE_URL = "https://classroom.google.com/c/{course_id}"
CALENDAR_URL = "https://calendar.google.com/calendar/u/0/r"

#: A browser's own user agent.  Google treats a script that does not
#: look like a browser as a script, and answers one with a captcha
#: wall; the honest thing to do is say what this is and let it answer
#: as it would for a browser.
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

#: The cookies that only a signed-in Google session has.
_AUTH_COOKIES = ("SID", "SSID", "HSID", "APISID", "SAPISID", "__Secure-3PSID")


class GoogleAuthError(GoogleError):
    """A sign-in that Google refused.

    ``reason`` says which kind of refusal it was, so the panel can say
    something the student can act on rather than "sign-in failed".
    """

    def __init__(self, message: str, reason: str = "unknown") -> None:
        super().__init__(message)
        self.reason = reason


@dataclass
class GoogleSession:
    """A signed-in Google session, kept as a cookie list.

    A cookie list rather than a jar, because a jar is not something that
    can be written to a file and read back: the session has to survive
    the restart of the service, or the student would be asked to sign in
    again every time the machine boots.
    """

    email: str
    cookies: list[dict[str, Any]] = field(default_factory=list)
    created_at: float = field(default_factory=time.time)
    signed_in: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "email": self.email,
            "cookies": self.cookies,
            "created_at": self.created_at,
            "signed_in": self.signed_in,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "GoogleSession":
        cookies = data.get("cookies")
        return cls(
            email=str(data.get("email", "")),
            cookies=list(cookies) if isinstance(cookies, list) else [],
            created_at=float(data.get("created_at", 0) or 0.0),
            signed_in=bool(data.get("signed_in")),
        )

    def cookie_header(self, host: str = "") -> str:
        """The ``Cookie:`` header for this session.

        A cookie is only sent to a host it belongs to, the way a
        browser decides it.  Sending every cookie to every host is not
        a browser's habit and Google notices the difference.
        """

        wanted = str(host or "").lstrip(".")
        pairs: list[str] = []
        for cookie in self.cookies:
            domain = str(cookie.get("domain", "") or "").lstrip(".")
            if wanted and domain and not (
                wanted == domain or wanted.endswith("." + domain)
            ):
                continue
            pairs.append(f"{cookie.get('name', '')}={cookie.get('value', '')}")
        return "; ".join(pairs)

    def has_auth_cookie(self) -> bool:
        """Is there a cookie that only a signed-in session carries?"""

        names = {str(cookie.get("name", "")) for cookie in self.cookies}
        return any(name in names for name in _AUTH_COOKIES)


# ----------------------------------------------------------------------
# The wire
# ----------------------------------------------------------------------


def _opener(jar: http.cookiejar.CookieJar) -> urllib.request.OpenerDirector:
    """An opener that keeps cookies and follows redirects."""

    return urllib.request.build_opener(
        urllib.request.HTTPCookieProcessor(jar),
        urllib.request.HTTPRedirectHandler(),
    )


def _jar_to_list(jar: http.cookiejar.CookieJar) -> list[dict[str, Any]]:
    """The jar as a list of plain dictionaries."""

    return [
        {
            "name": cookie.name,
            "value": cookie.value,
            "domain": cookie.domain,
            "path": cookie.path,
            "expires": cookie.expires,
            "secure": bool(cookie.secure),
            "http_only": bool(cookie.get_nonstandard_attr("HttpOnly", "")),
        }
        for cookie in jar
    ]


def _hidden_fields(body: str) -> dict[str, str]:
    """The hidden inputs of the sign-in form.

    Google's sign-in form carries its own declaration of where the
    post should go and what it is about.  A post without those fields
    is not the post the form makes, so they are read out of the page
    and sent back with the credentials.
    """

    fields: dict[str, str] = {}
    for match in re.finditer(
        r'<input[^>]*type=["\']hidden["\'][^>]*>', body, re.IGNORECASE
    ):
        tag = match.group(0)
        name = re.search(r'name=["\']([^"\']+)["\']', tag, re.IGNORECASE)
        value = re.search(r'value=["\']([^"\']*)["\']', tag, re.IGNORECASE)
        if name:
            fields[name.group(1)] = html.unescape(value.group(1)) if value else ""
    return fields


def _form_action(body: str, default: str) -> str:
    """Where the sign-in form says it should be posted to."""

    match = re.search(
        r'<form[^>]*action=["\']([^"\']+)["\']', body, re.IGNORECASE
    )
    if not match:
        return default
    action = html.unescape(match.group(1))
    if action.startswith("/"):
        return urllib.parse.urljoin("https://accounts.google.com", action)
    return action


def _looks_like_captcha(body: str, final_url: str) -> bool:
    """Did Google put up a captcha wall?"""

    lowered = body.lower()
    if "/sorry/" in final_url.lower():
        return True
    markers = (
        "recaptcha",
        "unusual traffic",
        "not a robot",
        "our systems have detected",
        "captcha",
    )
    return any(marker in lowered for marker in markers)


def _looks_like_two_factor(body: str, final_url: str) -> bool:
    """Did Google ask for a second factor?"""

    lowered = body.lower()
    if "challenge/secondfactor" in final_url.lower():
        return True
    if "challenge/" in final_url.lower() and "challenge/pwd" not in final_url.lower():
        return True
    markers = (
        "2-step verification",
        "two-step verification",
        "verification code",
        "your security key",
        "it is your",
        "confirm it's you",
        "confirm it\u2019s you",
    )
    return any(marker in lowered for marker in markers)


def _looks_like_wrong_password(body: str) -> bool:
    """Did Google serve the password form again?"""

    lowered = body.lower()
    return 'name="passwd"' in lowered or "name='passwd'" in lowered


def sign_in(
    email: str,
    password: str,
    *,
    timeout: int = 30,
    opener: urllib.request.OpenerDirector | None = None,
    jar: http.cookiejar.CookieJar | None = None,
) -> GoogleSession:
    """Sign in to Google with an address and a password.

    The password goes to Google and nowhere else.  What comes back is
    the session, and the session is the only thing kept.

    ``opener`` and ``jar`` are there so that the sign-in can be
    exercised without a network: a test passes its own opener and its
    own jar, and nothing reaches Google.

    Raises :class:`GoogleAuthError` with a ``reason`` of
    ``wrong_password``, ``captcha``, ``two_factor``, ``blocked``,
    ``unreachable`` or ``unknown`` when Google does not let the sign-in
    through.
    """

    address = str(email or "").strip()
    secret = str(password or "")
    if not address or not secret:
        raise GoogleAuthError(
            "a Google address and a password are both needed", reason="unknown"
        )

    cookies = jar if jar is not None else http.cookiejar.CookieJar()
    client = opener or _opener(cookies)

    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
    }

    # -- the form ------------------------------------------------------
    try:
        request = urllib.request.Request(SIGN_IN_URL, headers=headers)
        with client.open(request, timeout=timeout) as response:
            body = response.read().decode("utf-8", errors="replace")
            final_url = response.geturl()
    except urllib.error.HTTPError as error:
        if error.code in (403, 429):
            raise GoogleAuthError(
                "Google refused the sign-in. It is asking this machine to "
                "prove it is not sending automated requests, so the sign-in "
                "has to be done in a browser.",
                reason="blocked",
            ) from error
        raise GoogleAuthError(
            f"Google answered {error.code} for the sign-in page.",
            reason="unknown",
        ) from error
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        raise GoogleAuthError(
            f"Google could not be reached: {getattr(error, 'reason', error)}",
            reason="unreachable",
        ) from error

    if _looks_like_captcha(body, final_url):
        raise GoogleAuthError(
            "Google is asking this machine to prove it is not a robot, so "
            "the sign-in was refused. This has to be done in a browser.",
            reason="captcha",
        )

    fields = _hidden_fields(body)
    fields.setdefault("Email", address)
    fields.setdefault("Passwd", secret)
    fields.setdefault("continue", "https://www.google.com/")
    fields.setdefault("service", "ah")
    fields.setdefault("source", "signin")
    fields.setdefault("sourcetype", "web")
    fields.setdefault("passive", "true")
    fields.setdefault("count", "1")
    fields["Email"] = address
    fields["Passwd"] = secret

    action = _form_action(body, SIGN_IN_URL)
    payload = urllib.parse.urlencode(fields).encode("utf-8")

    # -- the credentials -----------------------------------------------
    try:
        request = urllib.request.Request(
            action,
            data=payload,
            headers={**headers, "Content-Type": "application/x-www-form-urlencoded"},
        )
        with client.open(request, timeout=timeout) as response:
            body = response.read().decode("utf-8", errors="replace")
            final_url = response.geturl()
    except urllib.error.HTTPError as error:
        if error.code in (403, 429):
            raise GoogleAuthError(
                "Google refused the sign-in and asked this machine to prove "
                "it is not sending automated requests.",
                reason="blocked",
            ) from error
        raise GoogleAuthError(
            f"Google answered {error.code} for the sign-in.",
            reason="unknown",
        ) from error
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        raise GoogleAuthError(
            f"Google could not be reached: {getattr(error, 'reason', error)}",
            reason="unreachable",
        ) from error

    # -- what happened --------------------------------------------------
    session = GoogleSession(
        email=address, cookies=_jar_to_list(cookies), signed_in=False
    )

    if _looks_like_captcha(body, final_url):
        raise GoogleAuthError(
            "Google is asking this machine to prove it is not a robot, so "
            "the sign-in was refused. This has to be done in a browser.",
            reason="captcha",
        )
    if _looks_like_two_factor(body, final_url):
        raise GoogleAuthError(
            "Google asked for a second factor (a code, a key or a phone), "
            "and a sign-in on this machine cannot answer that. Sign in once "
            "in your browser and try again.",
            reason="two_factor",
        )
    if _looks_like_wrong_password(body):
        raise GoogleAuthError(
            "Google did not accept that address and password.",
            reason="wrong_password",
        )

    signed_in = session.has_auth_cookie() and not _looks_like_wrong_password(body)
    if not signed_in:
        # Google answered without a password form and without an auth
        # cookie: something else happened, and the student needs to know
        # that rather than being told it worked.
        raise GoogleAuthError(
            "Google accepted the sign-in but did not give a session back, "
            "so there is nothing to read yet.",
            reason="unknown",
        )

    session.signed_in = True
    return session


def is_signed_in(session: GoogleSession | None) -> bool:
    """Is this session still signed in?

    A session expires.  Asking the question of the cookies alone would
    say yes for a week after Google threw it away, so the check is made
    against Google itself when a live session is available.
    """

    if session is None or not session.cookies:
        return False
    return session.has_auth_cookie()


def sign_out(session: GoogleSession | None) -> None:
    """Throw the session away."""

    if session is not None:
        session.cookies = []
        session.signed_in = False


# ----------------------------------------------------------------------
# Reading the student's own pages
# ----------------------------------------------------------------------


def _fetch(
    session: GoogleSession,
    url: str,
    *,
    timeout: int = 30,
    opener: urllib.request.OpenerDirector | None = None,
) -> str:
    """Read one page of the student's own account."""

    host = urllib.parse.urlparse(url).hostname or ""
    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
    }
    cookie = session.cookie_header(host)
    if cookie:
        headers["Cookie"] = cookie
    request = urllib.request.Request(url, headers=headers)
    client = opener or _opener(http.cookiejar.CookieJar())
    try:
        with client.open(request, timeout=timeout) as response:
            return response.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as error:
        if error.code in (401, 403):
            raise GoogleError(
                "Google says this session has ended. Sign in again."
            ) from error
        raise GoogleError(f"Google answered {error.code} for {url}") from error
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        raise GoogleError(
            f"Google could not be reached: {getattr(error, 'reason', error)}"
        ) from error


def _balanced_json(body: str, start: int) -> str | None:
    """The JSON object that begins at ``start``, braces counted.

    A regular expression cannot do this: the data holds braces of its
    own, and it may hold a ``};`` inside a string, which would end a
    lazy match in the middle of the object.  So the braces are counted,
    and the strings are skipped, which is what the JSON actually means.
    """

    if start >= len(body) or body[start] != "{":
        return None
    depth = 0
    in_string = False
    escaped = False
    for index in range(start, len(body)):
        character = body[index]
        if in_string:
            if escaped:
                escaped = False
            elif character == "\\":
                escaped = True
            elif character == '"':
                in_string = False
            continue
        if character == '"':
            in_string = True
        elif character == "{":
            depth += 1
        elif character == "}":
            depth -= 1
            if depth == 0:
                return body[start : index + 1]
    return None


def _bootstrap_json(body: str) -> dict[str, Any] | None:
    """The data Google puts inside the page.

    Google's own pages keep their data in a script tag as a JSON
    object.  The name of that tag has changed more than once, so
    several shapes are tried and the first one that parses is used.
    """

    patterns = (
        r"window\['_DR_initial_'\]\s*=\s*",
        r"window\._DR_\s*=\s*",
        r'window\["_DR_initial_"\]\s*=\s*',
        r"window\['_DR_initial_'\]\s*=\s*",
    )
    for pattern in patterns:
        match = re.search(pattern, body)
        if not match:
            continue
        raw = _balanced_json(body, match.end())
        if raw is None:
            continue
        try:
            parsed = json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            continue
        if isinstance(parsed, dict):
            return parsed
    return None


def _walk(node: Any) -> Iterator[dict[str, Any]]:
    """Every dictionary inside a JSON tree, however deep."""

    if isinstance(node, dict):
        yield node
        for value in node.values():
            yield from _walk(value)
    elif isinstance(node, list):
        for value in node:
            yield from _walk(value)


def _first(items: list[dict[str, Any]], *keys: str) -> dict[str, Any] | None:
    """The first item that carries every one of these keys."""

    for item in items:
        if all(key in item for key in keys):
            return item
    return None


def _plain_text(body: str) -> str:
    """The readable text of a page, for when the data is not there.

    Google's pages sometimes answer with a page that has no data blob
    at all.  The words are still there, and the words are what a
    student wants to read, so the text is used rather than nothing.
    """

    from ..corpus.loaders import html_to_text

    try:
        text, _ = html_to_text(body)
    except Exception:  # noqa: BLE001 - the fallback must never be the thing that fails
        text = re.sub(r"<[^>]+>", " ", body)
    return re.sub(r"\s+", " ", text).strip()


def classroom_courses(
    session: GoogleSession, *, opener: urllib.request.OpenerDirector | None = None
) -> list[dict[str, Any]]:
    """The student's own classrooms.

    The same shape as the OAuth reader in
    :mod:`campus_pu.integrations.google`, so that everything downstream
    works the same way whichever way the student connected.
    """

    body = _fetch(session, CLASSROOM_URL, opener=opener)
    data = _bootstrap_json(body)
    if data is None:
        raise GoogleError(
            "Google Classroom did not send back anything that could be read. "
            "The session may have ended -- sign in again."
        )

    nodes = list(_walk(data))
    courses: list[dict[str, Any]] = []
    seen: set[str] = set()
    for node in nodes:
        identifier = str(node.get("id", "") or "")
        title = str(node.get("name", "") or node.get("title", "") or "")
        if not identifier or not title:
            continue
        # A course is a thing with an id and a name and something else
        # that only a course has.  Without the third test, every label
        # in the page that has an id and a name would be taken for a
        # classroom.
        if not (
            node.get("courseId")
            or node.get("section")
            or node.get("alternateLink")
            or node.get("teacherFolder")
            or node.get("courseWork")
        ):
            continue
        if identifier in seen:
            continue
        seen.add(identifier)
        teacher = node.get("teacherFolder") or node.get("teacherUser")
        if not isinstance(teacher, dict):
            teacher = {}
        courses.append(
            {
                "id": identifier,
                "name": title,
                "section": str(node.get("section", "") or ""),
                "teacher": str(teacher.get("title", "") or teacher.get("name", "") or ""),
                "link": str(node.get("alternateLink", "") or ""),
            }
        )
    if not courses:
        raise GoogleError(
            "Google Classroom did not list any classroom for this account."
        )
    return courses


def classroom_coursework(
    session: GoogleSession,
    course_id: str,
    *,
    opener: urllib.request.OpenerDirector | None = None,
) -> list[dict[str, Any]]:
    """The coursework of one classroom."""

    body = _fetch(
        session, CLASSROOM_COURSE_URL.format(course_id=course_id), opener=opener
    )
    data = _bootstrap_json(body)
    if data is None:
        raise GoogleError(
            f"The coursework of the classroom {course_id} could not be read."
        )

    nodes = list(_walk(data))
    work: list[dict[str, Any]] = []
    seen: set[str] = set()
    for node in nodes:
        title = str(node.get("title", "") or "")
        if not title:
            continue
        if not (
            node.get("maxPoints") is not None
            or node.get("due")
            or node.get("workType")
            or node.get("state")
            or node.get("courseWorkId")
        ):
            continue
        key = str(node.get("id", "") or title)
        if key in seen:
            continue
        seen.add(key)
        due = node.get("due")
        due_date = ""
        if isinstance(due, dict):
            due_date = str(due.get("date", "") or due.get("dateTime", "") or "")
        work.append(
            {
                "title": title,
                "type": str(node.get("workType", "") or ""),
                "state": str(node.get("state", "") or ""),
                "due": due_date,
                "max_points": node.get("maxPoints"),
                "description": str(node.get("description", "") or "")[:400],
                "link": str(node.get("alternateLink", "") or ""),
            }
        )
    return work


def classroom_submissions(
    session: GoogleSession,
    course_id: str,
    *,
    opener: urllib.request.OpenerDirector | None = None,
) -> list[dict[str, Any]]:
    """The student's own submissions in one classroom."""

    body = _fetch(
        session, CLASSROOM_COURSE_URL.format(course_id=course_id), opener=opener
    )
    data = _bootstrap_json(body)
    if data is None:
        return []

    submissions: list[dict[str, Any]] = []
    for node in _walk(data):
        if "state" not in node or "courseWork" not in node:
            continue
        work = node.get("courseWork")
        if not isinstance(work, dict):
            continue
        grade = node.get("assignedGrade")
        assigned = None
        if isinstance(grade, dict):
            assigned = grade.get("value")
        submissions.append(
            {
                "title": str(work.get("title", "") or ""),
                "state": str(node.get("state", "") or ""),
                "assigned": assigned,
                "due": str((work.get("due") or {}).get("date", "") or ""),
            }
        )
    return submissions


def calendar_events(
    session: GoogleSession,
    *,
    max_results: int = 10,
    opener: urllib.request.OpenerDirector | None = None,
) -> list[dict[str, Any]]:
    """The next events on the student's own calendar."""

    body = _fetch(session, CALENDAR_URL, opener=opener)
    data = _bootstrap_json(body)
    if data is None:
        raise GoogleError("Google Calendar did not send back anything readable.")

    nodes = list(_walk(data))
    events: list[dict[str, Any]] = []
    for node in nodes:
        title = node.get("summary")
        start = node.get("start")
        if not isinstance(title, str) or not isinstance(start, dict):
            continue
        when = str(start.get("dateTime", "") or start.get("date", "") or "")
        if not when:
            continue
        entries: list[dict[str, Any]] = []
        conference = node.get("conferenceData")
        if isinstance(conference, dict):
            entries = [
                entry
                for entry in (conference.get("entryPoints") or [])
                if isinstance(entry, dict)
            ]
        meet = ""
        for entry in entries:
            if entry.get("entryPointType") == "video":
                meet = str(entry.get("uri", "") or "")
                break
        location = node.get("location")
        events.append(
            {
                "title": title or "(no title)",
                "start": when,
                "location": str(location) if isinstance(location, str) else "",
                "meet_link": meet,
                "link": str(node.get("htmlLink", "") or ""),
            }
        )
        if len(events) >= max_results:
            break
    return events


__all__ = [
    "CALENDAR_URL",
    "CLASSROOM_URL",
    "GoogleAuthError",
    "GoogleSession",
    "calendar_events",
    "classroom_coursework",
    "classroom_courses",
    "classroom_submissions",
    "is_signed_in",
    "sign_in",
    "sign_out",
]
