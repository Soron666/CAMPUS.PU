"""The personal layer: the student's own records, as evidence.

CAMPUS.PU answers from the university's public documents.  A personal
assistant has to answer from *your* documents too -- your attendance,
your results, your assignments, your calendar -- and it has to say which
is which, because a fact about you and a fact about the university are
not the same kind of fact.

So this module does three things:

1. **Decides whether a question is personal.**  "What is the tuition fee
   for BSc in CSE?" is a university question.  "How much have I missed?"
   is a personal one.  The decision is by keyword, and it is
   deliberately conservative: a question that is not personal is
   answered from the corpus exactly as before.

2. **Collects the personal evidence**, from the connectors the student
   has authorised: their own SIMS record, their Google Classroom
   coursework, their calendar, their Zoom meetings.

3. **Returns it as citable passages**, labelled ``P1``, ``P2`` ..., so a
   citation can say "your SIMS record" and mean it.

Everything here runs against the signed-in user's own credentials.  A
personal question from one student can only ever reach that student's
own records.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Callable

from .integrations import google as google_api
from .integrations import sims as sims_api
from .integrations import whatsapp as whatsapp_api
from .integrations import zoom as zoom_api

#: Which subjects a question can be about, and the words that mean it.
#: The words are matched on the whole word, case-insensitively.
TOPICS: dict[str, tuple[str, ...]] = {
    "attendance": (
        "attendance", "attended", "absent", "absentism", "missed", "present",
        "percentage", "how many classes",
    ),
    "results": (
        "result", "results", "grade", "grades", "cgpa", "gpa", "marks", "score",
        "scores", "transcript", "credit earned", "performance",
    ),
    "schedule": (
        "schedule", "timetable", "routine", "class time", "when do i have",
        "what class", "today's class", "period",
    ),
    "exam": ("exam", "examination", "question paper", "routine of exam", "midterm", "final"),
    "fees": (
        "fee", "fees", "payment", "paid", "pay", "due", "dues", "bill",
        "bills", "money", "tuition", "waiver", "outstanding", "arrears",
        "scholarship", "instalment",
    ),
    "coursework": (
        "assignment", "assignments", "homework", "classroom", "deadline",
        "submission", "quiz", "coursework", "due this week",
    ),
    "calendar": (
        "meeting", "meetings", "schedule a meeting", "calendar", "event",
        "appointment", "today",
    ),
    "zoom": ("zoom", "video call", "video meeting"),
    "whatsapp": ("whatsapp", "group", "group chat", "send it to", "share it"),
}

#: Personal subjects that the corpus can also answer.  When a question
#: touches one of these, the personal record is still the better source,
#: but the university documents are worth having beside it.
PERSONAL_SUBJECTS = {
    "attendance": "SIMS",
    "results": "SIMS",
    "schedule": "SIMS",
    "exam": "SIMS",
    "fees": "SIMS",
    "coursework": "Google Classroom",
    "calendar": "Google Calendar",
    "zoom": "Zoom",
    "whatsapp": "WhatsApp",
}


@dataclass
class PersonalSource:
    """One piece of the student's own record, ready to be cited."""

    label: str
    title: str
    text: str
    origin: str = ""
    account: str = ""
    locator: str = ""

    def to_payload(self) -> dict[str, Any]:
        return {
            "label": self.label,
            "chunk_id": f"personal-{self.origin.lower()}-{self.label.lower()}",
            "document": self.title,
            "page": None,
            "section": self.origin,
            "locator": self.locator or self.title,
            "authority": "personal",
            "url": "",
            "alt_urls": [],
            "score": 1.0,
            "lexical_score": 1.0,
            "dense_score": 1.0,
            "snippet": self.text[:280],
        }


@dataclass
class PersonalContext:
    """The personal evidence for one question."""

    sources: list[PersonalSource] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    topics: list[str] = field(default_factory=list)
    actions: list[dict[str, Any]] = field(default_factory=list)

    def empty(self) -> bool:
        return not self.sources


def detect_topics(question: str) -> list[str]:
    """Which personal subjects a question is about.

    The words are matched on the whole word, case-insensitively, with the
    punctuation taken off first: "How much have I missed?" ends in a
    question mark, and a trigger that still carries its question mark
    never matches anything.  That is not a hypothetical -- it is why
    "What is my attendance?" read no topic at all and the assistant
    never asked SIMS for the attendance it was being asked about.
    """

    lowered = (question or "").lower()
    words = {word.strip(".,?!:;\"'()[]") for word in lowered.split() if word}
    topics: list[str] = []
    for topic, triggers in TOPICS.items():
        for trigger in triggers:
            if " " in trigger:
                # A phrase: it has to appear in the question as it is.
                if trigger in lowered:
                    topics.append(topic)
                    break
            elif trigger in words:
                topics.append(topic)
                break
    return topics


#: Words that make a question about the *university's rules* rather than
#: about the student.  "What is the attendance policy?" and "how much
#: have I missed?" share a topic word and nothing else, and treating the
#: first as a personal question would send the assistant to the student's
#: SIMS record for a question no SIMS record can answer.
POLICY_WORDS = frozenset(
    {
        "policy", "policies", "rule", "rules", "regulation", "regulations",
        "procedure", "procedures", "criteria", "criterion", "guideline",
        "guidelines", "eligibility", "requirement", "requirements", "penalty",
        "penalties", "system", "form", "forms", "process", "provision",
        "provisions", "clause", "clauses", "section", "sections", "act",
        "acts", "notice", "notices", "announcement", "announcements", "circular",
        "circulars", "portal", "website", "office", "dean", "chairman",
        "provost", "registrar", "calculated", "calculated?", "calculate",
        "computed", "computation", "formula", "derived", "grading",
        "structure", "structured", "distribution", "programme", "program",
        "curriculum", "outline", "syllabus", "declared", "grading",
    }
)

#: The openings that make a question about *the* thing rather than
#: about *your* thing.  "What is the fee?" is the university's fee;
#: "What is my fee?" is yours.  The distinction is the whole of it.
UNIVERSITY_FRAMING = (
    "what is the",
    "what are the",
    "what does the",
    "how is the",
    "how does the",
    "how are the",
    "which office",
    "who is the",
    "where can i",
)

#: Phrases that are personal even when a policy word is present, because
#: they name the student's own record rather than the rule about it.
PERSONAL_RECORD_PHRASES = (
    "my attendance", "my cgpa", "my gpa", "my result", "my results",
    "my mark", "my marks", "my grade", "my grades", "my score", "my scores",
    "my fee", "my fees", "my dues", "my schedule", "my timetable", "my routine",
    "my exam", "my exams", "my assignment", "my assignments", "my homework",
    "my submission", "my submissions", "my transcript", "my credit",
    "my courses", "my classes",
)


def _is_personal(question: str) -> bool:
    """Is this a question about the student, rather than about the university?

    The order of the tests is the point:

    1. A phrase that names the student's own record -- "my attendance" --
       is personal whatever else the question says.
    2. "What is the ..." is the university's.  So is a question that
       names a rule, a policy or a regulation.
    3. Otherwise a first-person word means a personal question: "how
       much have I missed?", "do I have classes today?"
    4. Otherwise a short question about a topic is personal: "attendance?"
       on its own is a student asking about their own attendance.
    5. Otherwise it is a university question, and the corpus answers it.
    """

    lowered = (question or "").lower()
    words = {word.strip(".,?!:;\"'()[]") for word in lowered.split() if word}

    if any(phrase in lowered for phrase in PERSONAL_RECORD_PHRASES):
        return True

    if any(lowered.startswith(frame) or f" {frame}" in lowered for frame in UNIVERSITY_FRAMING):
        return False

    if words & POLICY_WORDS:
        return False

    personal_words = (
        "my", "mine", "myself", "i", "me", "am i", "do i", "did i", "have i",
        "what did i", "when do i", "how many of my", "show me", "tell me",
    )
    if words & set(personal_words):
        return True

    # A bare topic -- "attendance?", "my dues", "cgpa" -- is a student
    # asking about themselves.  A long question about a topic is a
    # question about the university, and the corpus is the right place
    # to look.
    if detect_topics(question) and len(words) <= 4:
        return True

    return False


class PersonalResolver:
    """Collects the personal evidence for a question."""

    def __init__(
        self,
        *,
        account_store: Any,
        user: Any,
        settings: Any = None,
        fetch_sims: Callable[[Any], Any] | None = None,
    ) -> None:
        self.store = account_store
        self.user = user
        self.settings = settings
        #: Overridable so that the tests can answer without a network.
        self.fetch_sims = fetch_sims or self._fetch_sims
        self._cache: dict[str, dict[str, Any]] = {}

    # -- the connectors -------------------------------------------------

    def _fetch_sims(self, credentials: dict[str, Any]) -> dict[str, Any]:
        """Read the student's SIMS record."""

        session = sims_api.SimsSession(username=credentials.get("account", ""))
        session.login(credentials.get("secret", ""))
        facts = session.read()
        return session.to_dict()

    def _google_tokens(self) -> google_api.GoogleTokens | None:
        credentials = self.store.connector_for(self.user, "google")
        if not credentials:
            return None
        extra = credentials.get("extra") or {}
        tokens = google_api.GoogleTokens.from_dict(extra.get("tokens", {}))
        if not tokens.access_token:
            return None
        return tokens

    def _google_access_token(self) -> str:
        tokens = self._google_tokens()
        if tokens is None:
            return ""
        credentials = self.store.connector_for(self.user, "google") or {}
        extra = credentials.get("extra") or {}
        client_id = extra.get("client_id", "")
        client_secret = extra.get("client_secret", "")
        import time

        if tokens.expires_at and tokens.expires_at > time.time() + 60:
            return tokens.access_token
        try:
            refreshed = google_api.refresh_tokens(
                tokens, client_id=client_id, client_secret=client_secret
            )
        except google_api.GoogleError:
            return ""
        self.store.connect(
            self.user,
            "google",
            secret="",
            account=credentials.get("account", ""),
            extra={**extra, "tokens": refreshed.to_dict()},
        )
        return refreshed.access_token

    def _zoom_credentials(self) -> zoom_api.ZoomCredentials:
        credentials = self.store.connector_for(self.user, "zoom")
        extra = (credentials or {}).get("extra") or {}
        return zoom_api.ZoomCredentials(
            access_token=extra.get("access_token", ""),
            account_id=extra.get("account_id", ""),
            client_id=extra.get("client_id", ""),
            client_secret=extra.get("client_secret", ""),
        )

    # -- collection ------------------------------------------------------

    def collect(self, question: str) -> PersonalContext:
        """The personal evidence for a question."""

        context = PersonalContext()
        if self.user is None:
            return context
        topics = detect_topics(question)
        context.topics = topics
        # The decision is made once, here, and it is the same decision
        # for every connector: a question about the university's rules is
        # never answered from the student's own account.  Without this
        # the topic words alone would be enough to send a fetch to
        # SIMS for "what is the attendance policy?".
        if not _is_personal(question):
            return context

        labels = 0

        def add(title: str, text: str, origin: str, locator: str = "") -> None:
            nonlocal labels
            if not text.strip():
                return
            labels += 1
            context.sources.append(
                PersonalSource(
                    label=f"P{labels}",
                    title=title,
                    text=text.strip(),
                    origin=origin,
                    account=self.user.email,
                    locator=locator or title,
                )
            )

        if "whatsapp" in topics:
            self._collect_whatsapp(context, add)
        if any(topic in topics for topic in ("attendance", "results", "schedule", "exam", "fees")):
            self._collect_sims(context, add, topics)
        if "coursework" in topics:
            self._collect_classroom(context, add)
        if "calendar" in topics or "zoom" in topics:
            self._collect_calendar(context, add, topics)
        if "zoom" in topics:
            self._collect_zoom(context, add)

        return context

    def _collect_sims(self, context: PersonalContext, add: Callable[..., None], topics: list[str]) -> None:
        credentials = self.store.connector_for(self.user, "sims")
        if not credentials or not credentials.get("secret"):
            context.notes.append(
                "SIMS is not connected for this account, so your own record could "
                "not be read."
            )
            return
        try:
            payload = self._cached_sims(credentials)
        except Exception as error:  # noqa: BLE001 - reported to the student
            context.notes.append(f"Your SIMS record could not be read: {error}")
            return
        facts = [sims_api.Fact(**item) for item in payload.get("facts", [])]
        if not facts:
            context.notes.append("SIMS answered, but it returned no records for this account.")
            return
        grouped = sims_api.group_facts(facts)
        wanted = [topic for topic in topics if topic in grouped]
        for topic in wanted or list(grouped):
            section = grouped[topic]
            text = sims_api.facts_to_passage(
                section, heading=f"Your SIMS record -- {topic}"
            )
            add(f"Your SIMS record: {topic}", text, "SIMS", f"SIMS {topic}")

    def _cached_sims(self, credentials: dict[str, Any]) -> dict[str, Any]:
        """Read SIMS once and keep the result for a short while.

        The student area is fetched live each time it is asked for --
        these are the student's own records and they change -- but not
        twice in the same conversation.

        The cache lives in the account store rather than in this
        resolver, because a resolver is built per request and a cache
        that dies with the request is not a cache.  It is the student's
        own record, keyed by their own account, and it is dropped after
        five minutes so that a mark entered in the office is visible
        soon after.
        """

        import time

        key = f"sims:{credentials.get('account', '')}"
        cached = self._cache.get(key)
        if cached and time.time() - cached.get("_fetched_at", 0) < 300:
            return cached

        stored = self.store.get_record(self.user, "sims") or {}
        if (
            stored.get("facts")
            and time.time() - stored.get("_fetched_at", 0) < 300
        ):
            self._cache[key] = stored
            return stored

        payload = self.fetch_sims(credentials)
        payload["_fetched_at"] = time.time()
        self._cache[key] = payload
        self.store.set_record(self.user, "sims", payload)
        return payload

    def _collect_classroom(self, context: PersonalContext, add: Callable[..., None]) -> None:
        token = self._google_access_token()
        if not token:
            context.notes.append(
                "Google Classroom is not connected for this account, so your "
                "assignments could not be read."
            )
            return
        try:
            course_list = google_api.courses(token)
        except google_api.GoogleError as error:
            context.notes.append(f"Google Classroom could not be read: {error}")
            return
        lines = []
        for course in course_list:
            lines.append(
                f"Course: {course['name']} ({course['section'] or 'no section'})"
                f" -- teacher {course['teacher'] or 'not given'}"
            )
            try:
                for work in google_api.coursework(token, course["id"]):
                    due = work.get("due") or "no due date"
                    state = work.get("state") or ""
                    lines.append(
                        f"Assignment: {work['title']} -- course {course['name']}, "
                        f"due {due}, state {state}"
                    )
            except google_api.GoogleError:
                continue
        add(
            "Your Google Classroom",
            "Your Google Classroom\n" + "\n".join(lines),
            "Google Classroom",
            "Google Classroom coursework",
        )

    def _collect_calendar(self, context: PersonalContext, add: Callable[..., None], topics: list[str]) -> None:
        token = self._google_access_token()
        if not token:
            if "calendar" in topics:
                context.notes.append(
                    "Google Calendar is not connected for this account, so your "
                    "calendar could not be read."
                )
            return
        try:
            events = google_api.upcoming_events(token)
        except google_api.GoogleError as error:
            context.notes.append(f"Google Calendar could not be read: {error}")
            return
        lines = [
            f"Event: {event['title']} -- {event['start']}"
            + (f" -- {event['meet_link']}" if event.get("meet_link") else "")
            for event in events
        ]
        add(
            "Your Google Calendar",
            "Your Google Calendar\n" + "\n".join(lines),
            "Google Calendar",
            "Google Calendar events",
        )

    def _collect_zoom(self, context: PersonalContext, add: Callable[..., None]) -> None:
        credentials = self._zoom_credentials()
        if not credentials.configured():
            context.notes.append(
                "Zoom is not connected for this account, so your meetings could "
                "not be read."
            )
            return
        try:
            meetings = zoom_api.list_meetings(credentials)
        except zoom_api.ZoomError as error:
            context.notes.append(f"Zoom could not be read: {error}")
            return
        lines = [
            f"Meeting: {meeting['topic']} -- {meeting['start']} -- {meeting['join_url']}"
            for meeting in meetings
        ]
        add("Your Zoom meetings", "Your Zoom meetings\n" + "\n".join(lines), "Zoom", "Zoom meetings")

    def _collect_whatsapp(self, context: PersonalContext, add: Callable[..., None]) -> None:
        """WhatsApp is a door, not a source, unless it is connected.

        With the Cloud API set up, the messages the student receives in
        the groups the assistant is in are read as evidence.  Without it,
        the assistant can still *share* an answer into a group.
        """

        credentials = self.store.connector_for(self.user, "whatsapp")
        if not credentials:
            return
        extra = credentials.get("extra") or {}
        groups = extra.get("groups") or []
        if groups:
            lines = [f"WhatsApp group: {group.get('name', '')} -- {group.get('id', '')}" for group in groups]
            add(
                "Your WhatsApp groups",
                "Your WhatsApp groups\n" + "\n".join(lines),
                "WhatsApp",
                "WhatsApp groups",
            )


def share_to_whatsapp(text: str, *, phone: str = "") -> str:
    """The link that opens WhatsApp with an answer ready to send."""

    return whatsapp_api.share_url(text, phone=phone)


def dumps(payload: Any) -> str:
    return json.dumps(payload, ensure_ascii=False)
