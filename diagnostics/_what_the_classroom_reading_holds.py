"""What does the classroom reading actually hold, right now?

The answer to the Pathao question is in the teacher's post -- the one
that lists the topics of the course's exam.  Sometimes the reading holds
that post and the model answers; sometimes the reading holds the post's
title and nothing else, and the model has nothing to answer with and
declines.

So the reading is looked at: every course, every assignment, every
post, and how much of each post's text came back.

    C:\\Python314\\python.exe diagnostics\\_what_the_classroom_reading_holds.py
"""

from __future__ import annotations

import pathlib
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
sys.path.insert(0, str(INSTALL))

from campus_pu.api.accounts import Accounts  # noqa: E402
from campus_pu.config import Settings  # noqa: E402

STUDENT = "241337037@student.presidency.edu.bd"


def show(settings, label: str) -> None:
    accounts = Accounts(settings, {})
    user = accounts.store.get_user_by_email(STUDENT)
    record = accounts.store.get_record(user, "classroom") or {}
    print("=" * 72)
    print("##", label)
    print("=" * 72)
    print("fetched at:", record.get("_fetched_at"))
    courses = record.get("courses") or []
    print("courses:", len(courses))
    for course in courses:
        print(
            f" - {course.get('name')} ({course.get('section')}) "
            f"teacher {course.get('teacher')}"
        )
        if course.get("error"):
            print("     error:", course.get("error"))
        if course.get("posts_error"):
            print("     posts_error:", course.get("posts_error"))
        for work in course.get("assignments") or []:
            print(
                f"     work: {work.get('title')} | due {work.get('due')} | "
                f"state {work.get('state')} | submitted {work.get('submission_state')}"
            )
        for post in course.get("posts") or []:
            text = str(post.get("text") or "")
            print(
                f"     post: {post.get('title')} | {post.get('date')} | "
                f"{len(text)} chars of text | {text[:70]!r}"
            )
    print()


def main() -> int:
    settings = Settings.from_env()
    show(settings, "the copy the service kept")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
