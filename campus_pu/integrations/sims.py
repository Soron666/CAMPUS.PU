"""The SIMS connector: the student's own record, and nothing else.

SIMS (sims.presidency.edu.bd) is the university's student information
system.  A student signs in there with their own username and password
and sees their academic and financial records: grade reports, class
schedule, exam schedule, attendance.

This connector logs in exactly the way a browser does -- a form POST to
``/users/login`` with the two field names the form uses -- and then reads
the pages that make up the student area.  There is no bypass, no
credential stuffing, no attempt to read anybody else's record: the
credentials are the ones the student typed into their own account, and
the connector is handed them by the account store for one signed-in
user and no other.

What it returns is *facts*, not pages: each table on a page is read as
rows of labelled values, using the same table reader the corpus loader
uses, so that "Attendance: 87%" survives as a fact instead of a wall of
HTML.  Those facts become citable passages in the answer, so a citation
can say "your SIMS record" and mean it.
"""

from __future__ import annotations

import html
import http.cookiejar
import json
import re
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from typing import Any

from ..corpus.tables import table_rows

DEFAULT_BASE_URL = "http://sims.presidency.edu.bd"

#: The pages of the student area, and what each one is called.
#:
#: Only ``/students`` is confirmed: it is the address SIMS itself links
#: to as "Student Section" on its own login page.  The rest are the
#: addresses its login page describes in words -- "academic and financial
#: records, grade reports, class schedule, exam schedule" -- and they
#: are the ones a SIMS installation of this vintage is known to use.
#:
#: Each one is optional and each one is checked: a path that does not
#: exist, or that this student may not open, is recorded as an error
#: against that page and the rest of the record is read anyway.  A
#: connector that guesses wrong shows up as one missing section rather
#: than as a silent empty answer.
STUDENT_PAGES: dict[str, str] = {
    "profile": "/students",
    "results": "/students/results",
    "schedule": "/students/schedule",
    "attendance": "/students/attendance",
    "fees": "/students/fees",
    "exam": "/students/exams",
}


class SimsError(Exception):
    """Something went wrong talking to SIMS."""


class SimsAuthError(SimsError):
    """The username or the password was not accepted."""


@dataclass
class Fact:
    """One piece of the student's own record."""

    section: str
    label: str
    value: str
    source: str = "SIMS"

    def as_text(self) -> str:
        return f"{self.label}: {self.value}"

    def to_dict(self) -> dict[str, Any]:
        return {
            "section": self.section,
            "label": self.label,
            "value": self.value,
            "source": self.source,
        }


@dataclass
class SimsSession:
    """A logged-in SIMS session for one student."""

    username: str
    base_url: str = DEFAULT_BASE_URL
    facts: list[Fact] = field(default_factory=list)
    pages: list[dict[str, Any]] = field(default_factory=list)
    _opener: Any = None

    # -- the wire -------------------------------------------------------

    def _build_opener(self) -> Any:
        if self._opener is None:
            jar = http.cookiejar.CookieJar()
            opener = urllib.request.build_opener(
                urllib.request.HTTPCookieProcessor(jar),
                urllib.request.HTTPRedirectHandler(),
            )
            opener.addheaders = [
                ("User-Agent", "Mozilla/5.0 (Windows NT 10.0; Win64; x64) CAMPUS.PU/1.0"),
                ("Accept", "text/html,application/xhtml+xml"),
            ]
            self._opener = opener
        return self._opener

    def _get(self, path: str) -> str:
        url = urllib.parse.urljoin(self.base_url, path)
        try:
            with self._build_opener().open(url, timeout=25) as response:
                raw = response.read()
                charset = response.headers.get_content_charset() or "utf-8"
                return raw.decode(charset, errors="replace")
        except urllib.error.HTTPError as error:
            raise SimsError(f"SIMS answered {error.code} for {path}") from error
        except urllib.error.URLError as error:
            raise SimsError(f"SIMS could not be reached: {error.reason}") from error
        except TimeoutError as error:
            raise SimsError("SIMS did not answer in time") from error

    def _post_form(self, path: str, fields: dict[str, str]) -> str:
        url = urllib.parse.urljoin(self.base_url, path)
        data = urllib.parse.urlencode(fields).encode("utf-8")
        request = urllib.request.Request(
            url,
            data=data,
            headers={
                "Content-Type": "application/x-www-form-urlencoded",
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) CAMPUS.PU/1.0",
            },
        )
        try:
            with self._build_opener().open(request, timeout=25) as response:
                raw = response.read()
                charset = response.headers.get_content_charset() or "utf-8"
                return raw.decode(charset, errors="replace")
        except urllib.error.HTTPError as error:
            raise SimsError(f"SIMS answered {error.code} for {path}") from error
        except urllib.error.URLError as error:
            raise SimsError(f"SIMS could not be reached: {error.reason}") from error

    # -- signing in -----------------------------------------------------

    def login(self, password: str) -> "SimsSession":
        """Sign in with the student's own credentials.

        The form posts ``data[User][username]`` and
        ``data[User][password]``; the cookie that comes back is the
        session.  A failed sign-in raises :class:`SimsAuthError`.
        """

        if not self.username or not password:
            raise SimsAuthError("a SIMS username and password are both needed")
        body = self._post_form(
            "/users/login",
            {
                # The hidden field the real form carries.  CakePHP reads
                # it as the form's own declaration of the method, and a
                # post without it is not the post the form makes.
                "_method": "POST",
                "data[User][username]": self.username,
                "data[User][password]": password,
            },
        )
        if not self._looks_logged_in(body):
            raise SimsAuthError("SIMS did not accept that username and password")
        return self

    def _looks_logged_in(self, body: str) -> bool:
        """Did the sign-in work?

        SIMS redirects to the student area on success and back to the
        login form on failure.  The check is deliberately simple: the
        login form is the thing we know how to recognise.
        """

        lowered = body.lower()
        if 'name="data[user][password]"' in lowered:
            return False
        if "student section" in lowered or "/students" in lowered:
            return True
        return "logout" in lowered or "dashboard" in lowered

    # -- reading the student area ---------------------------------------

    def read(self, paths: dict[str, str] | None = None) -> list[Fact]:
        """Read the student area and turn it into facts."""

        paths = paths or STUDENT_PAGES
        facts: list[Fact] = []
        pages: list[dict[str, Any]] = []
        for key, path in paths.items():
            try:
                body = self._get(path)
            except SimsError as error:
                pages.append({"key": key, "path": path, "error": str(error)})
                continue
            if self._looks_logged_in(body):
                pages.append({"key": key, "path": path, "error": "the session was not accepted"})
                continue
            found = facts_from_page(body, key, source=self.username)
            facts.extend(found)
            pages.append({"key": key, "path": path, "facts": len(found)})
        self.facts = facts
        self.pages = pages
        return facts

    def to_dict(self) -> dict[str, Any]:
        return {
            "username": self.username,
            "base_url": self.base_url,
            "facts": [fact.to_dict() for fact in self.facts],
            "pages": self.pages,
        }


# ----------------------------------------------------------------------
# Reading a page
# ----------------------------------------------------------------------

_TAG_RE = re.compile(r"<[^>]+>")
_SCRIPT_RE = re.compile(r"<(script|style)[^>]*>.*?</\1>", re.IGNORECASE | re.DOTALL)


def strip_html(source: str) -> str:
    """The visible text of a page."""

    cleaned = _SCRIPT_RE.sub(" ", source)
    cleaned = re.sub(r"<br\s*/?>", "\n", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"</(p|div|tr|li|h[1-6])>", "\n", cleaned, flags=re.IGNORECASE)
    cleaned = _TAG_RE.sub(" ", cleaned)
    cleaned = html.unescape(cleaned)
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in cleaned.splitlines()]
    return "\n".join(line for line in lines if line)


def facts_from_page(body: str, section: str, *, source: str = "SIMS") -> list[Fact]:
    """Turn a SIMS page into facts.

    Tables become rows of labelled values (the same reader the corpus
    loader uses), and a definition list -- a label followed by a value --
    becomes a fact as well, because SIMS prints a student's own details
    that way.
    """

    facts: list[Fact] = []

    for table in re.findall(r"<table.*?</table>", body, re.IGNORECASE | re.DOTALL):
        for row in table_rows(table):
            facts.append(Fact(section=section, label=row, value="", source=source))

    for label, value in re.findall(
        r'<span class="label">(.*?)</span>\s*<span class="value">(.*?)</span>',
        body,
        re.IGNORECASE | re.DOTALL,
    ):
        facts.append(
            Fact(
                section=section,
                label=strip_html(label).strip(),
                value=strip_html(value).strip(),
                source=source,
            )
        )

    if not facts:
        # No tables and no definition list: take the headings and the
        # first lines of the page, which is often where SIMS puts a
        # student's name, id and current semester.
        for line in strip_html(body).splitlines():
            line = line.strip()
            if 3 < len(line) < 160 and ":" not in line:
                facts.append(Fact(section=section, label=line, value="", source=source))
            if len(facts) >= 12:
                break

    return facts


def facts_to_passage(facts: list[Fact], *, heading: str) -> str:
    """Facts as one passage, so that a citation can point at them."""

    if not facts:
        return ""
    lines = [heading]
    for fact in facts:
        if fact.value:
            lines.append(f"{fact.label}: {fact.value}")
        else:
            lines.append(fact.label)
    return "\n".join(lines)


def group_facts(facts: list[Fact]) -> dict[str, list[Fact]]:
    """Facts grouped by the section they came from."""

    grouped: dict[str, list[Fact]] = {}
    for fact in facts:
        grouped.setdefault(fact.section, []).append(fact)
    return grouped


def passage_from_payload(payload: dict[str, Any], *, heading: str) -> str:
    """Rebuild a passage from a stored record."""

    facts = [Fact(**item) for item in payload.get("facts", [])]
    return facts_to_passage(facts, heading=heading)


def dumps(payload: dict[str, Any]) -> str:
    return json.dumps(payload, ensure_ascii=False)
