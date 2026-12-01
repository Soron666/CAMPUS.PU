"""Is the classroom really read again, every time it is asked for?

The rule is that every pull is live: a kept copy is only the
fallback, and the student is told when they are reading an older
reading.  This asks the resolver for the classroom and says how long
it took and whether what came back was live.

A browser reading takes tens of seconds.  A copy that was already in
the store comes back in milliseconds, and the two are not the same
thing.
"""

from __future__ import annotations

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
        resolver = PersonalResolver(account_store=store, user=user)

        started = time.time()
        record = resolver._live_record("classroom")
        took = time.time() - started
        print("the classroom read took", round(took, 1), "seconds")
        if record is None:
            print("   the reading failed, so the kept copy would be used")
        else:
            courses = record.get("courses") or []
            print("   courses read now:", len(courses))
            for course in courses:
                posts = course.get("posts") or []
                print(
                    "   -",
                    course.get("name", "")[:46],
                    "| posts:",
                    len(posts),
                    "| assignments:",
                    len(course.get("assignments") or []),
                )
            fetched = record.get("_fetched_at")
            if fetched:
                print("   fetched at:", time.strftime("%H:%M:%S", time.localtime(fetched)))
        print("\n   the notes:", resolver.notes() or "(none)")
    finally:
        store.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
