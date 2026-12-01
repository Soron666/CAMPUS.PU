"""Why does a connected Google not answer?

The student says Google is connected but the classroom and the calendar
cannot be read.  The message they saw was

    Your own record could not be read: 'PersonalResolver' object has no
    attribute '_notes'

which is a crash in the *reporting* of the failure, not the failure
itself -- the real reason Google gave is behind it.  So this asks the
live account directly:

  * is the Google connector there, and is it a session or a token?
  * what does the Classroom read actually say?
  * what does the Calendar read actually say?

No secret is printed: the cookies are counted, not shown.
"""

from __future__ import annotations

import pathlib
import sys
import traceback

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
sys.path.insert(0, str(INSTALL))

from campus_pu.accounts import AccountStore  # noqa: E402
from campus_pu.config import Settings  # noqa: E402


def main() -> int:
    # The accounts live in one place on the machine now, and the running
    # service reads that place -- so the session is started **there**, or
    # the service is asked as a stranger.
    settings = Settings.from_env()
    store = AccountStore(
        pathlib.Path(settings.accounts_db),
        master_key=pathlib.Path(settings.accounts_key),
    )
    from campus_pu.integrations import google as google_api
    from campus_pu.integrations import google_session as google_session_api
    from campus_pu.personal import PersonalResolver

    for user in store.list_users():
        print("=" * 60)
        print("account:", user.email, "id", user.id)
        connector = store.connector_for(user, "google")
        if not connector:
            print("  no google connector")
            continue
        extra = connector.get("extra") or {}
        tokens = extra.get("tokens") or {}
        secret = connector.get("secret") or ""
        print("  connector keys:", sorted(connector.keys()))
        print("  has a secret blob:", bool(secret), f"({len(secret)} chars)")
        print("  extra keys:", sorted(extra.keys()))
        print("  token keys:", sorted(tokens.keys()))
        print("  has an access token:", bool(tokens.get("access_token")))
        print("  has a refresh token:", bool(tokens.get("refresh_token")))
        print("  client id set:", bool(extra.get("client_id")))

        resolver = PersonalResolver(account_store=store, user=user, settings=settings)
        session = resolver._google_session()
        token = resolver._google_access_token()
        print("  -> the resolver sees a session:", bool(session))
        print("  -> the resolver sees an access token:", bool(token))
        if session:
            print("     session cookies:", len(getattr(session, "cookies", {}) or {}))
            print("     session signed in:", getattr(session, "signed_in", None))

        if token:
            print()
            print("  the classroom, with the token:")
            try:
                courses = google_api.courses(token)
                print("    ->", len(courses), "courses")
            except Exception as error:  # noqa: BLE001 - the point is to see it
                print("    !!", type(error).__name__, error)
        if session:
            print()
            print("  the classroom, with the session:")
            try:
                courses = google_session_api.classroom_courses(session)
                print("    ->", len(courses), "courses")
                for course in courses[:6]:
                    print("       ", course.get("name"))
            except Exception as error:  # noqa: BLE001 - the point is to see it
                print("    !!", type(error).__name__, error)
                traceback.print_exc(limit=4)
            print()
            print("  the calendar, with the session:")
            try:
                events = google_session_api.calendar_events(session)
                print("    ->", len(events), "events")
                for event in events[:6]:
                    print("       ", event.get("title"), event.get("start"))
            except Exception as error:  # noqa: BLE001 - the point is to see it
                print("    !!", type(error).__name__, error)
                traceback.print_exc(limit=4)

    store.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

