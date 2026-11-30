"""Make a connected Google actually answer.

The student connected Google and the classroom and the calendar still
came back empty.  Three things were wrong, and they hid each other:

1. ``PersonalResolver`` had no ``_notes``, so the line that was meant
   to say *why* Google could not be read raised an ``AttributeError``
   instead.  The student was told "Your own record could not be read:
   'PersonalResolver' object has no attribute '_notes'" and the real
   reason never reached them.

2. The reason that was lost said the thing that was not true.  A
   connected Google that could not be read was reported as "Google
   Classroom is not connected for this account", which sends the
   student to connect something that is already connected.

3. A password session was read by downloading the HTML.  Google's pages
   draw themselves with JavaScript: the Classroom home page is a shell
   that fills itself in, and the Calendar is a grid that is drawn
   afterwards.  The download returned the shell, so the reader found no
   student's data in it and had nothing to say.  A session is now read
   in a browser, with the session's own cookies, once the page has
   drawn itself.
"""

from __future__ import annotations

import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent


def patch(name: str, old: str, new: str, marker: str) -> bool:
    path = ROOT / name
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
        work = work.replace("\r\n", "\n").replace("\n", "\r\n")
    path.write_bytes(work.encode("utf-8"))
    print("  patched:", name, marker)
    return True


# ── personal.py ─────────────────────────────────────────────────────────

IMPORT_OLD = """from .integrations import google as google_api
from .integrations import google_session as google_session_api"""

IMPORT_NEW = """from .integrations import google as google_api
from .integrations import google_pages
from .integrations import google_session as google_session_api"""

NOTES_OLD = """        #: Overridable so that the tests can answer without a network.
        self.fetch_sims = fetch_sims or self._fetch_sims
        self._cache: dict[str, dict[str, Any]] = {}"""

NOTES_NEW = """        #: Overridable so that the tests can answer without a network.
        self.fetch_sims = fetch_sims or self._fetch_sims
        self._cache: dict[str, dict[str, Any]] = {}
        #: What the reading could not do, in the reader's own words.  It
        #: is handed to the context, which is what the answer is written
        #: from.  The line that says *why* a read failed used to raise
        #: an AttributeError, and the student was shown the crash
        #: instead of the reason.
        self._notes: list[str] = []

    def _take_notes(self) -> str:
        \"\"\"The notes this reading made, and a clear hand of them over.\"\"\"

        if not self._notes:
            return ""
        note = " ".join(self._notes).strip()
        self._notes.clear()
        return note"""

CLASSROOM_COLLECT_OLD = """        record = self._cached_record("classroom", max_age=300)
        courses = (record or {}).get("courses")
        if courses is None:
            record = self._fetch_classroom_record()
            courses = (record or {}).get("courses")
        if not courses:
            context.notes.append(
                "Google Classroom is not connected for this account, so your "
                "assignments could not be read."
            )
            # The note is not something the model reads, so the fact is
            # also a passage: "what have I missed?" asks about the
            # assignments as well as the classes, and the answer has to
            # say that the assignment half could not be read and why.
            add(
                "Your Google Classroom",
                "Your Google Classroom\\n"
                "Google Classroom is not connected for this account, so your "
                "assignments could not be read and there is nothing here to "
                "say about the ones you have missed.  Connecting Google "
                "Classroom brings the coursework into this assistant, and the "
                "question can then be answered from it.",
                "Google Classroom",
                "Google Classroom coursework",
            )
            return"""

CLASSROOM_COLLECT_NEW = """        record = self._cached_record("classroom", max_age=300)
        courses = (record or {}).get("courses")
        if courses is None:
            record = self._fetch_classroom_record()
            courses = (record or {}).get("courses")
            reason = self._take_notes()
        else:
            reason = ""
        if not courses:
            # "Not connected" and "connected but could not be read" are
            # different problems, and only one of them is fixed by
            # connecting Google.  The student is told which one it is.
            if self._google_connected():
                problem = (
                    "Google Classroom is connected for this account, but your "
                    "coursework could not be read."
                    + (f" {reason}" if reason else "")
                )
            else:
                problem = (
                    "Google Classroom is not connected for this account, so your "
                    "assignments could not be read."
                )
            context.notes.append(problem)
            # The note is not something the model reads, so the fact is
            # also a passage: "what have I missed?" asks about the
            # assignments as well as the classes, and the answer has to
            # say that the assignment half could not be read and why.
            add(
                "Your Google Classroom",
                "Your Google Classroom\\n"
                + problem
                + " There is nothing here to say about the ones you have "
                "missed.  Connecting Google Classroom brings the coursework "
                "into this assistant, and the question can then be answered "
                "from it.",
                "Google Classroom",
                "Google Classroom coursework",
            )
            return"""

CLASSROOM_FETCH_OLD = """        token = self._google_access_token()
        session = None if token else self._google_session()
        if not token and not session:
            return None
        try:
            if token:
                course_list = google_api.courses(token)
            else:
                course_list = google_session_api.classroom_courses(session)
        except google_api.GoogleError as error:
            context_note = f"Google Classroom could not be read: {error}"
            self._notes.append(context_note)
            return None"""

CLASSROOM_FETCH_NEW = """        token = self._google_access_token()
        session = None if token else self._google_session()
        if not token and not session:
            return None
        if not token:
            # A password session is read in a browser.  Google's pages
            # draw themselves with JavaScript, so a download of the HTML
            # brings back a shell with no student's data in it.
            return self._classroom_in_a_browser(session)
        try:
            course_list = google_api.courses(token)
        except google_api.GoogleError as error:
            self._notes.append(f"Google Classroom could not be read: {error}")
            return None"""

CLASSROOM_BROWSER_OLD = """    def _fetch_calendar_record(self) -> list[dict[str, Any]] | None:"""

CLASSROOM_BROWSER_NEW = '''    def _classroom_in_a_browser(self, session: Any) -> dict[str, Any] | None:
        """The classroom, read in a browser with the student's session.

        The record that comes out is the same one the OAuth reader
        produces, so nothing downstream has to know which way the
        student connected.
        """

        try:
            payload = google_pages.classroom_snapshot(session)
        except Exception as error:  # noqa: BLE001 - a reading that fails is still an answer
            self._notes.append(f"Google Classroom could not be read: {error}")
            return None
        for course in payload.get("courses") or []:
            if course.get("error"):
                self._notes.append(
                    f"The coursework of {course.get('name', 'a course')} could "
                    f"not be read: {course['error']}"
                )
        try:
            self.store.set_record(self.user, "classroom", payload)
        except Exception:  # noqa: BLE001 - a record that cannot be cached is still usable
            pass
        return payload

    def _fetch_calendar_record(self) -> list[dict[str, Any]] | None:'''

CALENDAR_FETCH_OLD = """        token = self._google_access_token()
        session = None if token else self._google_session()
        if not token and not session:
            return None
        try:
            if token:
                events = google_api.upcoming_events(token)
            else:
                events = google_session_api.calendar_events(session)
        except google_api.GoogleError:
            return None
        payload = {"events": events, "_fetched_at": time.time()}"""

CALENDAR_FETCH_NEW = """        token = self._google_access_token()
        session = None if token else self._google_session()
        if not token and not session:
            return None
        if not token:
            # The calendar is drawn by JavaScript too, so a session is
            # read in a browser as well.
            try:
                events = google_pages.calendar_snapshot(session)
            except Exception as error:  # noqa: BLE001 - a reading that fails is still an answer
                self._notes.append(f"Google Calendar could not be read: {error}")
                return None
            payload = {"events": events, "_fetched_at": time.time()}
            try:
                self.store.set_record(self.user, "calendar", payload)
            except Exception:  # noqa: BLE001 - a record that cannot be cached is still usable
                pass
            return events
        try:
            events = google_api.upcoming_events(token)
        except google_api.GoogleError as error:
            self._notes.append(f"Google Calendar could not be read: {error}")
            return None
        payload = {"events": events, "_fetched_at": time.time()}"""

CALENDAR_COLLECT_OLD = """        record = self._cached_record("calendar", max_age=300)
        events = (record or {}).get("events")
        if events is None:
            events = self._fetch_calendar_record()
            if events is None:
                if "calendar" in topics:
                    context.notes.append(
                        "Google Calendar is not connected for this account, so your "
                        "calendar could not be read."
                    )
                return"""

CALENDAR_COLLECT_NEW = """        record = self._cached_record("calendar", max_age=300)
        events = (record or {}).get("events")
        if events is None:
            events = self._fetch_calendar_record()
            reason = self._take_notes()
            if events is None:
                if "calendar" in topics:
                    if self._google_connected():
                        context.notes.append(
                            "Google Calendar is connected for this account, but your "
                            "calendar could not be read."
                            + (f" {reason}" if reason else "")
                        )
                    else:
                        context.notes.append(
                            "Google Calendar is not connected for this account, so your "
                            "calendar could not be read."
                        )
                return"""


# ── refresh.py ──────────────────────────────────────────────────────────

REFRESH_CLASSROOM_OLD = """        token = resolver._google_access_token()
        if not token:
            return None
        courses: list[dict[str, Any]] = []
        failures: list[str] = []
        for course in google_api.courses(token):"""

REFRESH_CLASSROOM_NEW = """        token = resolver._google_access_token()
        if not token:
            # A password session is read in a browser, which the
            # answering path does when the student asks.  The refresher
            # does not start a browser every cycle for a record that
            # may not be wanted.
            return None
        courses: list[dict[str, Any]] = []
        failures: list[str] = []
        for course in google_api.courses(token):"""

REFRESH_CALENDAR_OLD = """        token = resolver._google_access_token()
        if not token:
            return None
        events = google_api.upcoming_events(token)"""

REFRESH_CALENDAR_NEW = """        token = resolver._google_access_token()
        if not token:
            # As with the classroom: the session is read in a browser,
            # and the answering path is where that happens.
            return None
        events = google_api.upcoming_events(token)"""


def main() -> int:
    made = 0
    made += patch("campus_pu/personal.py", IMPORT_OLD, IMPORT_NEW, "import-google-pages")
    made += patch("campus_pu/personal.py", NOTES_OLD, NOTES_NEW, "resolver-notes")
    made += patch("campus_pu/personal.py", CLASSROOM_COLLECT_OLD, CLASSROOM_COLLECT_NEW, "classroom-collect")
    made += patch("campus_pu/personal.py", CLASSROOM_FETCH_OLD, CLASSROOM_FETCH_NEW, "classroom-fetch")
    made += patch("campus_pu/personal.py", CLASSROOM_BROWSER_OLD, CLASSROOM_BROWSER_NEW, "classroom-browser")
    made += patch("campus_pu/personal.py", CALENDAR_FETCH_OLD, CALENDAR_FETCH_NEW, "calendar-fetch")
    made += patch("campus_pu/personal.py", CALENDAR_COLLECT_OLD, CALENDAR_COLLECT_NEW, "calendar-collect")
    made += patch("campus_pu/refresh.py", REFRESH_CLASSROOM_OLD, REFRESH_CLASSROOM_NEW, "refresh-classroom")
    made += patch("campus_pu/refresh.py", REFRESH_CALENDAR_OLD, REFRESH_CALENDAR_NEW, "refresh-calendar")
    print("patches made:", made)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
