"""How good is a classroom reading, and how often is it thin?

The classroom is read live, and the reading is not always whole: the
cards sometimes come back empty, and the stream sometimes comes back
with the newest post and none of its words.  A reading like that is
written over the copy that holds everything, and the answer is then
built on a classroom with nothing in it.

So the live reading is taken a few times in a row and each one is
weighed: the courses, the assignments, the posts, and how much of each
post's text came back.

    "C:\\Users\\Rasel-HR\\Desktop\\CAMPUS.PU (7)\\CAMPUS.PU\\.venv\\Scripts\\python.exe" ^
        diagnostics\\_how_good_is_a_classroom_reading.py
"""

from __future__ import annotations

import pathlib
import sys
import time

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
sys.path.insert(0, str(INSTALL))

from campus_pu.api.accounts import Accounts  # noqa: E402
from campus_pu.config import Settings  # noqa: E402

STUDENT = "241337037@student.presidency.edu.bd"
READS = 5


def weigh(record: dict) -> tuple[int, int, int, int]:
    """The courses, the assignments, the posts, and the words in them."""

    courses = (record or {}).get("courses") or []
    assignments = 0
    posts = 0
    words = 0
    for course in courses:
        assignments += len(course.get("assignments") or [])
        for post in course.get("posts") or []:
            posts += 1
            words += len(str(post.get("text") or ""))
    return len(courses), assignments, posts, words


def main() -> int:
    settings = Settings.from_env()
    accounts = Accounts(settings, {})
    user = accounts.store.get_user_by_email(STUDENT)

    for attempt in range(1, READS + 1):
        resolver = accounts.resolver(user)
        started = time.monotonic()
        record = resolver._fetch_classroom_record()
        elapsed = time.monotonic() - started
        if record is None:
            print(f"read {attempt}: the reading failed ({elapsed:.1f}s)")
        else:
            courses, assignments, posts, words = weigh(record)
            print(
                f"read {attempt}: {courses} courses, {assignments} assignments, "
                f"{posts} posts, {words} words of post ({elapsed:.1f}s)"
            )
            for course in record.get("courses") or []:
                if course.get("error"):
                    print("     error:", course.get("error"))
                if course.get("posts_error"):
                    print("     posts_error:", course.get("posts_error"))

    kept = accounts.store.get_record(user, "classroom") or {}
    print()
    print("the copy the service kept:", weigh(kept))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
