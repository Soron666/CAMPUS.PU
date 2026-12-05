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

#: The inputs of a form, and the hidden ones among them.  CakePHP puts a
#: token in the hidden fields of its forms and checks it when the form is
#: posted, so the sign-in form has to be read before it is posted.
_INPUT_TAG = re.compile(r"<input\b[^>]*>", re.IGNORECASE)
_INPUT_TYPE = re.compile(r"\btype\s*=\s*[\"\']?hidden\b", re.IGNORECASE)
_INPUT_NAME = re.compile(r"\bname\s*=\s*[\"\']([^\"\']+)[\"\']", re.IGNORECASE)
_INPUT_VALUE = re.compile(r"\bvalue\s*=\s*[\"\']([^\"\']*)[\"\']", re.IGNORECASE)


def _hidden_fields(body: str) -> dict[str, str]:
    """The hidden fields of a form, as the form carries them."""

    fields: dict[str, str] = {}
    for tag in _INPUT_TAG.findall(body or ""):
        if not _INPUT_TYPE.search(tag):
            continue
        name = _INPUT_NAME.search(tag)
        if not name:
            continue
        value = _INPUT_VALUE.search(tag)
        fields[name.group(1)] = value.group(1) if value else ""
    return fields

#: The pages of the student area, and what each one is called.
#:
#: These addresses were read from the student area's own menu on this
#: installation, so they are the fallback rather than a guess: the
#: connector reads that menu every time and prefers what it finds there,
#: which is what keeps it working on a deployment that names its pages
#: differently.  One of them -- attendance -- is not on the menu at all,
#: and that is reported rather than hidden.
STUDENT_PAGES: dict[str, str] = {
    "profile": "/students/profile",
    "results": "/students/completedCourses",
    "courses": "/students/registeredCourses",
    "schedule": "/students/classSchedule",
    "fees": "/students/semesterTransactions",
    "exam": "/students/examSchedule",
    "attendance": "/students/attendance",
}


#: What each section's menu link is likely to say.  The real addresses
#: are read from the student's own SIMS menu after sign-in, because the
#: paths above are guesses and a guess that is wrong gives a 404 page.
#:
#: These words are the ones the menu actually uses.  They were read off
#: the student's own student area: "Profile", "Bank Slips", "Semester
#: Statement", "Registered Courses", "Completed Courses", "Class
#: Schedule", "Exam Schedule", "Exam Admit Card", "Related Teachers".
#: The order matters -- the first word that matches a link wins, so
#: "Semester Statement" is tried before "fee", and "Completed Courses"
#: before "course".
SECTION_KEYWORDS: dict[str, tuple[str, ...]] = {
    "profile": ("profile", "personal", "my info"),
    "results": (
        "completed courses", "courses completed", "result", "results",
        "grade", "grades", "marksheet", "mark sheet", "transcript", "cgpa",
    ),
    "courses": (
        "registered courses", "registered course", "course registration",
        "registered",
    ),
    "fees": (
        "semester statement", "statement of account", "semester transactions",
        "fee", "fees", "payment history", "due", "dues", "ledger", "bill",
    ),
    "schedule": ("class schedule", "routine", "timetable", "schedule"),
    "exam": ("exam schedule", "exam admit card", "exam"),
    "attendance": ("attendance",),
}

#: The links that are documents rather than pages of the record: a
#: notice, a rate card, a payment flow chart.  One of them used to be
#: read as the student's fees, and the "facts" that came out of it were
#: the first bytes of a PDF file.
_DOCUMENT_SUFFIXES = (
    ".pdf", ".jpg", ".jpeg", ".png", ".gif", ".bmp", ".doc", ".docx", ".xls",
    ".xlsx", ".zip", ".txt", ".csv",
)

_NOT_FOUND_MARKERS = (
    "requested address was not found",
    "not found on this server",
    "page not found",
    "error 404",
    "404 not found",
)

_ANCHOR_RE = re.compile(
    r"<a\s[^>]*?href\s*=\s*[\"']([^\"']+)[\"'][^>]*>(.*?)</a>",
    re.IGNORECASE | re.DOTALL,
)


def looks_not_found(body: str) -> bool:
    """Is this SIMS's "no such page" page (it answers 200, not 404)?"""

    lowered = body.lower()
    return any(marker in lowered for marker in _NOT_FOUND_MARKERS)


def looks_like_document(body: str) -> bool:
    """Is this a file rather than a page?

    A PDF read as a page produces facts that are the first bytes of the
    file, which is worse than no facts at all: it looks like the
    student's record and it is not.
    """

    head = body[:400].lstrip()
    if head.startswith("%PDF") or head.startswith("PK\x03\x04") or head.startswith("\xff\xd8"):
        return True
    return "<" not in body


def extract_links(body: str) -> list[tuple[str, str]]:
    """The (href, text) of every link on a page."""

    links: list[tuple[str, str]] = []
    for href, inner in _ANCHOR_RE.findall(body):
        text = re.sub(r"\s+", " ", html.unescape(_TAG_RE.sub(" ", inner))).strip()
        href = html.unescape(href).strip()
        if not href or href.startswith(("#", "javascript:", "mailto:")):
            continue
        if "logout" in href.lower() or "logout" in text.lower():
            continue
        links.append((href, text))
    return links


#: The parts of the site that are not the student's record.  A link into
#: one of them is never a section, even when its text matches: the
#: menu carries "Create My Presidency Email Account!", and a rule that
#: matched the word "account" would have read that as the student's
#: fees.
_NOT_THE_RECORD = (
    "/users/", "/user/", "/admin/", "/faculty/", "/staff/", "/teacher/",
    "/login", "/logout", "/register", "/signup", "/password",
)


def is_document_link(href: str) -> bool:
    """Is this link a document rather than a page of the record?

    The student area's menu carries both: pages the student opens, and
    notices it links to (a payment flow chart, a fee notice, a PDF
    rate card).  A notice is not a record, and reading one as the
    student's own data produced exactly that: the "fees" of one student
    came back as the first bytes of a PDF file.
    """

    path = urllib.parse.urlparse(href).path.lower()
    return path.endswith(_DOCUMENT_SUFFIXES)


def discover_pages(
    links: list[tuple[str, str]],
    base_url: str,
    student_area: str = "/students",
) -> dict[str, str]:
    """Match the student's own menu links to the sections we read.

    Three rules, and each of them was learned from a mistake:

    1. Only links on the SIMS host are followed.
    2. A link out of the record -- an account setting, a sign-out, a
       staff page -- is never a section, whatever its text says.
    3. A document is never a section.  See :func:`is_document_link`.

    When two links match the same section, the one inside the student
    area wins: the menu of a university-wide page can also say
    "Results", and the published results of the university are not the
    student's record.
    """

    host = urllib.parse.urlparse(base_url).netloc
    prefix = "/" + student_area.strip("/") + "/"
    found: dict[str, str] = {}
    for key, words in SECTION_KEYWORDS.items():
        candidates: list[tuple[bool, str]] = []
        for word in words:
            for href, text in links:
                if word not in text.lower():
                    continue
                full = urllib.parse.urljoin(base_url + "/", href)
                parsed = urllib.parse.urlparse(full)
                if parsed.netloc != host:
                    continue
                if is_document_link(full):
                    continue
                if parsed.path.lower().startswith(_NOT_THE_RECORD):
                    continue
                candidates.append((parsed.path.startswith(prefix), full))
            if candidates:
                break
        if not candidates:
            continue
        candidates.sort(key=lambda item: not item[0])
        found[key] = candidates[0][1]
    return found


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
    _landing: str = ""
    links: list[str] = field(default_factory=list)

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
        ``data[User][password]``, **and the hidden fields the form itself
        carries**; the cookie that comes back is the session.  A failed
        sign-in raises :class:`SimsAuthError`.
        """

        if not self.username or not password:
            raise SimsAuthError("a SIMS username and password are both needed")
        fields = self._the_form_s_own_fields()
        fields["data[User][username]"] = self.username
        fields["data[User][password]"] = password
        body = self._post_form("/users/login", fields)
        if not self._looks_logged_in(body):
            raise SimsAuthError("SIMS did not accept that username and password")
        self._landing = body
        return self

    def _the_form_s_own_fields(self) -> dict[str, str]:
        """The hidden fields the sign-in form carries.

        CakePHP reads them when the form is posted, and a post without
        them is not the post the form makes.  The sign-in then fails
        quietly: the page comes back, it is neither the login form nor
        the student area, and there was nothing to say why.  So the form
        is read first, and its own fields are sent back with the
        username and the password.
        """

        fields: dict[str, str] = {"_method": "POST"}
        try:
            body = self._get("/users/login")
        except SimsError:
            # The form could not be read.  The sign-in is still tried:
            # a deployment that carries no token in its form works.
            return fields
        fields.update(_hidden_fields(body))
        fields.setdefault("_method", "POST")
        return fields

    @staticmethod
    def _is_login_page(body: str) -> bool:
        """Is this the sign-in form (so: not signed in)?"""

        lowered = body.lower()
        return (
            'name="data[user][password]"' in lowered
            or "name='data[user][password]'" in lowered
        )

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

        if paths is None:
            paths = self._resolve_paths()
        facts: list[Fact] = []
        pages: list[dict[str, Any]] = []
        # One page can answer more than one question -- the statement of
        # account is both the fees and the semester record -- so the body
        # is fetched once and read twice rather than fetched twice.
        bodies: dict[str, str] = {}
        for key, path in paths.items():
            full = urllib.parse.urljoin(self.base_url + "/", path)
            try:
                if full in bodies:
                    body = bodies[full]
                else:
                    body = self._get(path)
                    bodies[full] = body
            except SimsError as error:
                pages.append({"key": key, "path": path, "error": str(error)})
                continue
            if looks_like_document(body):
                pages.append({
                    "key": key, "path": path,
                    "error": "that address is a document, not a page of the record",
                })
                continue
            if looks_not_found(body):
                pages.append({
                    "key": key, "path": path,
                    "error": "SIMS has no page at this address",
                })
                continue
            # The page is refused only when it IS the login form: SIMS
            # sends an unauthenticated request back to it.  (This test
            # used to be written the other way round -- "looks logged
            # in" -- which threw away every page of a working session
            # and left the student with "connected" and no data.)
            if self._is_login_page(body):
                pages.append({"key": key, "path": path, "error": "the session was not accepted"})
                continue
            found = facts_from_page(body, key, source=self.username)
            facts.extend(found)
            pages.append({"key": key, "path": path, "facts": len(found)})
        self.facts = facts
        self.pages = pages
        return facts

    def _resolve_paths(self) -> dict[str, str]:
        """The pages to read: the student's own menu first, guesses after.

        The menu is read from the page SIMS shows after sign-in and from
        the student area itself.  A section whose link is found uses that
        link; a section with none keeps the guessed address, and if that
        one is wrong the error says so instead of printing a 404 page as
        if it were the student's record.
        """

        links = extract_links(self._landing)
        try:
            links += extract_links(self._get(STUDENT_PAGES["profile"]))
        except SimsError:
            pass
        self.links = sorted({f"{text} -> {href}" for href, text in links if text})[:40]
        found = discover_pages(links, self.base_url, STUDENT_PAGES["profile"])
        merged = dict(STUDENT_PAGES)
        merged.update(found)
        return merged

    def page_errors(self) -> list[str]:
        """One line per page that could not be read, for the student."""

        return [
            f"{page['key']} ({page['path']}): {page['error']}"
            for page in self.pages
            if page.get("error")
        ]

    def to_dict(self) -> dict[str, Any]:
        return {
            "username": self.username,
            "base_url": self.base_url,
            "facts": [fact.to_dict() for fact in self.facts],
            "pages": self.pages,
            "links": self.links,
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


_ROW_RE = re.compile(r"<tr[^>]*>(.*?)</tr>", re.IGNORECASE | re.DOTALL)
_CELL_RE = re.compile(r"<t[dh][^>]*>(.*?)</t[dh]>", re.IGNORECASE | re.DOTALL)
_GROUP_CLASS_RE = re.compile(r"rp_group_title", re.IGNORECASE)


def grouped_table_rows(table: str) -> list[str]:
    """The rows of a table that groups its rows under a heading.

    SIMS prints the courses a student has completed under one heading
    per semester: a full-width row carrying the semester's name, and
    then the courses of that semester.  The plain table reader loses
    that grouping, and the shared reader adds the group to *every* cell
    instead -- so one course came out as "CSE107 (Spring-24); Title:
    Introduction to Computer Science (Spring-24); Section: 15
    (Spring-24); Credit: 3.00 (Spring-24); Grade: A (Spring-24)", five
    times over, and the passage that answers "how was my last semester"
    was mostly the same word again.

    Here the group is read once and written once, at the front of the
    row, which is also where a student expects to find it.
    """

    rows: list[str] = []
    header: list[str] | None = None
    group = ""
    for row in _ROW_RE.findall(table):
        cells = _CELL_RE.findall(row)
        texts = [strip_html(cell).strip() for cell in cells]
        texts = [text for text in texts if text not in ("", "\xa0")]
        if not texts:
            # An empty row, or a footer row of non-breaking spaces.
            continue
        if _GROUP_CLASS_RE.search(row):
            # The heading of the group the rows below belong to.
            group = texts[0]
            continue
        if header is None and len(texts) > 1:
            header = texts
            continue
        if header is None:
            header = texts
            continue
        pairs = [
            f"{name}: {value}"
            for name, value in zip(header, texts)
            if value and name
        ]
        if not pairs:
            continue
        line = "; ".join(pairs)
        if group:
            line = f"{group} -- {line}"
        rows.append(line)
    return rows


def facts_from_page(body: str, section: str, *, source: str = "SIMS") -> list[Fact]:
    """Turn a SIMS page into facts.

    Tables become rows of labelled values (the same reader the corpus
    loader uses), and a definition list -- a label followed by a value --
    becomes a fact as well, because SIMS prints a student's own details
    that way.
    """

    facts: list[Fact] = []

    for table in re.findall(r"<table.*?</table>", body, re.IGNORECASE | re.DOTALL):
        if _GROUP_CLASS_RE.search(table):
            # A table with group headings: read it with the group kept.
            for row in grouped_table_rows(table):
                facts.append(Fact(section=section, label=row, value="", source=source))
            continue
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
        # No tables and no definition list: take the lines that carry the
        # student's own details, and nothing else.
        #
        # The exam page is one of these -- SIMS renders it as the menu,
        # with no table at all.  Read as a record, the menu said the
        # student has an exam ("Exam Schedule", "Exam Admit Card"), the
        # answerer took that as the record holding an exam, and the model
        # was asked for the invigilator of an exam the record does not
        # have -- and answered with a teacher from the faculty list.
        #
        # A line therefore has to carry the student's own details: a
        # labelled value, or their student id.  A heading that is a menu
        # item is not a fact about anybody, and a page that holds only
        # the menu holds nothing.
        student_id = (source or "").strip()
        for line in strip_html(body).splitlines():
            line = line.strip()
            if not (3 < len(line) < 160):
                continue
            if ":" in line or (student_id and student_id in line):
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
