"""What does the stored classroom record say about CSE403.17?

The student showed a Classroom page that says "Turned in late" with a
file attached, and CAMPUS.PU answered that the assignment "was not
turned in".  One of those two is wrong about the student's own work.

This reads the record the assistant builds its answer from -- the
stored Classroom record -- and prints every piece of coursework for the
course the student named, with its state.

Usage:
    python diagnostics/_read_the_classroom_record.py "CSE403"
"""

from __future__ import annotations

import json
import pathlib
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
sys.path.insert(0, str(INSTALL))

STUDENT = "241337037@student.presidency.edu.bd"


def main() -> int:
    wanted = sys.argv[1] if len(sys.argv) > 1 else "CSE403"

    from campus_pu.accounts import AccountStore
    from campus_pu.config import Settings

    settings = Settings.from_env()
    store = AccountStore(
        pathlib.Path(settings.accounts_db),
        master_key=pathlib.Path(settings.accounts_key),
    )
    try:
        user = store.get_user_by_email(STUDENT)
        record = store.get_record(user, "classroom") or {}
    finally:
        store.close()

    courses = record.get("courses") or []
    print(f"courses in the record: {len(courses)}")
    print(f"fetched at: {record.get('_fetched_at')}")

    for course in courses:
        name = str(course.get("name") or "")
        if wanted.lower() not in name.lower():
            continue
        print("=" * 70)
        print("course:", name)
        print("  course keys:", sorted(course.keys()))
        for work in course.get("coursework") or course.get("assignments") or []:
            print("-" * 70)
            print("  ", json.dumps(work, ensure_ascii=False)[:600])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
