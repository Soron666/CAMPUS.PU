"""What kind of work is in the student's classrooms?

"What assignments do I have?" came back with fifteen things, and most
of them were lectures: "Lecture Slide 1", "CSE437 Course Outline",
"Class recording from 22 November 2026".  Google writes the kind of a
piece of work in ``workType``, and this prints it, so the filter is
written against what Google actually says and not against a guess.
"""

from __future__ import annotations

import pathlib
import sys

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
sys.path.insert(0, str(INSTALL))


def main() -> int:
    from campus_pu.accounts import AccountStore
    from campus_pu.config import Settings

    # The accounts live in one place on the machine now, and the running
    # service reads that place -- so the session is started **there**, or
    # the service is asked as a stranger.
    settings = Settings.from_env()
    store = AccountStore(
        pathlib.Path(settings.accounts_db),
        master_key=pathlib.Path(settings.accounts_key),
    )
    user = store.list_users()[0]
    record = store.get_record(user, "google_classroom")
    store.close()
    courses = (record or {}).get("courses") or []
    print("courses:", len(courses))
    for course in courses:
        print()
        print("course:", course.get("name"), "|", course.get("section"))
        for work in course.get("assignments") or []:
            print(
                "   type={!r:28} state={!r:12} max={!r:6} due={!r:26} {}".format(
                    work.get("type"),
                    work.get("state"),
                    work.get("max_points"),
                    work.get("due"),
                    str(work.get("title"))[:60],
                )
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
