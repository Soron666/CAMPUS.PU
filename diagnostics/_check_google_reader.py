"""The reader, against the student's own Google.

This runs the new browser reader against the live account and prints
what came out: the classrooms, their coursework, and the events on the
calendar.  It is the proof that a connected Google now answers.
"""

from __future__ import annotations

import pathlib
import sys

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
WORK = pathlib.Path(r"C:\Users\Rasel-HR\.minimax-agent\projects\campus-pu")
sys.path.insert(0, str(INSTALL))
sys.path.insert(0, str(WORK))


def main() -> int:
    from campus_pu.accounts import AccountStore
    from campus_pu.config import Settings
    from campus_pu.integrations import google_pages
    from campus_pu.personal import PersonalResolver
    from campus_pu.util import ensure_ascii_stream

    ensure_ascii_stream()
    # The accounts live in one place on the machine now, and the running
    # service reads that place -- so the session is started **there**, or
    # the service is asked as a stranger.
    settings = Settings.from_env()
    store = AccountStore(
        pathlib.Path(settings.accounts_db),
        master_key=pathlib.Path(settings.accounts_key),
    )
    resolver = None
    for user in store.list_users():
        if not store.connector_for(user, "google"):
            continue
        resolver = PersonalResolver(account_store=store, user=user, settings=settings)
        print("account:", user.email)
    if resolver is None:
        store.close()
        raise SystemExit("no google session")

    print("a browser is available:", google_pages.available())
    session = resolver._google_session()
    if session is None:
        store.close()
        raise SystemExit("no google session")

    print()
    print("== the classroom ==")
    snapshot = google_pages.classroom_snapshot(session)
    for course in snapshot.get("courses") or []:
        print()
        print("  ", course.get("name"), "|", course.get("section"), "|", course.get("teacher"))
        print("     id:", course.get("id"))
        if course.get("error"):
            print("     ERROR:", course["error"])
        for work in course.get("assignments") or []:
            print(
                "     - %-28s due %-22s state %s"
                % (work.get("title"), work.get("due") or "-", work.get("state") or "-")
            )
    print()
    print("== the calendar ==")
    events = google_pages.calendar_snapshot(session)
    for event in events:
        print("  ", event.get("start") or "-", "|", event.get("title"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
