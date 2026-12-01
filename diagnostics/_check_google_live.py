"""Does the Google connection still work, and does it keep itself?

Three things are asked, in order:

1. does a **live** read of the classroom work right now?
2. when it does not, does the reader **renew the session by itself** with
   the password it kept -- so that the student never has to press
   "Sign in again"?
3. does the connection **stay** in the panel until the student presses
   "Disconnect"?

The renewal is done through the reader's own door, so this is the same
path the assistant takes when a student asks a question.
"""

from __future__ import annotations

import json
import pathlib
import sys
import time

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
sys.path.insert(0, str(INSTALL))


def main() -> int:
    from campus_pu.accounts import AccountStore
    from campus_pu.config import Settings
    from campus_pu.personal import PersonalResolver

    # The accounts live in one place on the machine now, and the running
    # service reads that place -- so the session is started **there**, or
    # the service is asked as a stranger.
    settings = Settings.from_env()
    store = AccountStore(
        pathlib.Path(settings.accounts_db),
        master_key=pathlib.Path(settings.accounts_key),
    )
    try:
        user = store.list_users()[0]
        resolver = PersonalResolver(account_store=store, user=user, settings=settings)
        resolver.load()

        print("-- is it connected, as the panel says --")
        print("   connected:", resolver._google_connected())
        print("   a password is kept:", bool(resolver._google_password()))

        print("\n-- a live read of the classroom --")
        started = time.time()
        record = resolver._live_record("classroom")
        print("   it took", round(time.time() - started, 1), "seconds")
        courses = (record or {}).get("courses") or []
        print("   courses:", len(courses))
        for course in courses[:4]:
            print("     -", course.get("name"), "|", course.get("section"))
        for note in resolver.notes():
            print("   note:", note)

        print("\n-- and the calendar --")
        started = time.time()
        calendar = resolver._live_record("calendar")
        print("   it took", round(time.time() - started, 1), "seconds")
        events = (calendar or {}).get("events") or []
        print("   events:", len(events))
        for note in resolver.notes():
            print("   note:", note)
    finally:
        store.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
