"""The panel and the answer must show the same reading.

The panel's own record drawer read Google over plain HTTP, while the
answer read it in a browser.  Both are the student's own Google, but
only the browser can **renew** a session that has gone old -- plain HTTP
has no way to answer Google's password prompt.  So the two disagreed:

* the answer read the classroom, signed in again by itself, and
  answered from the newest posts;
* the panel, a moment later or a moment before, said *"Google Classroom
  could not be read: ... the session may have ended -- sign in again"*.

That is the same false alarm as before, in a different place, and it is
worse in a way: the panel is where the student looks to see whether
Google is connected.

So the panel shows **the reading the answer was built from** -- the
record the answering path keeps -- and says, in the same words the
SIMS card uses, that it has not been read yet when there is none.  The
OAuth route is left alone: its token renews itself, so a plain reading
of it is honest.
"""

from __future__ import annotations

import pathlib

ROOT = pathlib.Path(r"C:\Users\Rasel-HR\.minimax-agent\projects\campus-pu")
ACCOUNTS = ROOT / "campus_pu" / "api" / "accounts.py"

EDITS: list[tuple[str, str]] = [
    (
        """        # Google: by the OAuth token if there is one, and by the
        # password session if there is not.  The student may have
        # connected either way, and the panel shows the same thing
        # whichever way it was done.
        token = resolver._google_access_token()
        session = None if token else resolver._google_session()
        if token or session:
            try:
                if token:
                    course_list = google_api.courses(token)
                else:
                    course_list = google_session_api.classroom_courses(session)
                for course in course_list:
                    entry = {
                        "name": course["name"],
                        "section": course["section"],
                        "teacher": course["teacher"],
                        "assignments": [],
                    }
                    try:
                        if token:
                            works = google_api.coursework(token, course["id"])
                        else:
                            works = google_session_api.classroom_coursework(
                                session, course["id"]
                            )
                        for work in works:
                            entry["assignments"].append(
                                {
                                    "title": work["title"],
                                    "due": work.get("due"),
                                    "state": work.get("state"),
                                    "link": work.get("link", ""),
                                }
                            )
                    except google_api.GoogleError:
                        pass
                    summary["classroom"].append(entry)
            except google_api.GoogleError as error:
                summary["notes"].append(f"Google Classroom could not be read: {error}")

            try:
                if token:
                    summary["calendar"] = google_api.upcoming_events(token)
                else:
                    summary["calendar"] = google_session_api.calendar_events(session)
            except google_api.GoogleError as error:
                summary["notes"].append(f"Google Calendar could not be read: {error}")
""",
        """        # Google: by the OAuth token if there is one, and by the
        # password session if there is not.  The student may have
        # connected either way, and the panel shows the same thing
        # whichever way it was done.
        #
        # **A password session is shown as the answering path read it.**
        # The panel used to make a reading of its own, over plain HTTP,
        # and a plain HTTP reading cannot renew a session that has gone
        # old -- it has no way to answer Google's password prompt.  So
        # the panel said "the session may have ended -- sign in again"
        # while the answer, read a moment later in a browser, worked
        # and had renewed the session by itself.  The panel shows the
        # record that path keeps, so the two cannot disagree.
        token = resolver._google_access_token()
        session = None if token else resolver._google_session()
        if token or session:
            if token:
                try:
                    for course in google_api.courses(token):
                        entry = {
                            "name": course["name"],
                            "section": course["section"],
                            "teacher": course["teacher"],
                            "assignments": [],
                        }
                        try:
                            works = google_api.coursework(token, course["id"])
                            for work in works:
                                entry["assignments"].append(
                                    {
                                        "title": work["title"],
                                        "due": work.get("due"),
                                        "state": work.get("state"),
                                        "link": work.get("link", ""),
                                    }
                                )
                        except google_api.GoogleError:
                            pass
                        summary["classroom"].append(entry)
                except google_api.GoogleError as error:
                    summary["notes"].append(
                        f"Google Classroom could not be read: {error}"
                    )
                try:
                    summary["calendar"] = google_api.upcoming_events(token)
                except google_api.GoogleError as error:
                    summary["notes"].append(
                        f"Google Calendar could not be read: {error}"
                    )
            else:
                record = _store().get_record(user, "classroom") or {}
                for course in record.get("courses") or []:
                    summary["classroom"].append(
                        {
                            "name": course.get("name", ""),
                            "section": course.get("section", ""),
                            "teacher": course.get("teacher", ""),
                            "assignments": [
                                {
                                    "title": work.get("title", ""),
                                    "due": work.get("due", ""),
                                    "state": work.get("state", ""),
                                    "link": work.get("link", ""),
                                }
                                for work in (course.get("assignments") or [])
                            ],
                        }
                    )
                events = (_store().get_record(user, "calendar") or {}).get("events")
                if events:
                    summary["calendar"] = events
                if not record.get("courses"):
                    summary["notes"].append(
                        "Google Classroom is connected but has not been read yet. "
                        "Ask a question about your own record and it will be."
                    )
""",
    ),
]


def patch(path: pathlib.Path, edits: list[tuple[str, str]], marker: str) -> bool:
    """Apply the edits to one file, keeping the endings it already had."""
    raw = path.read_bytes()
    crlf = raw.count(b"\r\n") > raw.count(b"\n") / 2
    text = raw.decode("utf-8").replace("\r\n", "\n")
    if marker in text:
        print(f"{path.name}: already patched")
        return False
    for old, new in edits:
        if old not in text:
            print(f"{path.name}: NOT FOUND -- {old.splitlines()[0][:70]}")
            return False
        text = text.replace(old, new, 1)
    out = text.replace("\n", "\r\n") if crlf else text
    path.write_bytes(out.encode("utf-8"))
    print(f"{path.name}: patched ({len(edits)} edits)")
    return True


def main() -> int:
    ok = patch(ACCOUNTS, EDITS, "A password session is shown as the answering path read it")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
