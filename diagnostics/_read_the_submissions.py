"""Can the session reader see what the student has handed in?

The stored classroom record says the state of "Assignment 1" in
"263 CSE403.17 Internet and Web Technologies" is **empty** -- so the
assistant had no evidence at all, and said the work was "not turned
in".  The student's own page says "Turned in late".

This asks the session reader for the student's submissions in that
course and prints them, so that the state is seen rather than guessed
at.

Usage:
    python diagnostics/_read_the_submissions.py "CSE403"
"""

from __future__ import annotations

import json
import pathlib
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
sys.path.insert(0, str(INSTALL))

STUDENT = "241000001@student.presidency.edu.bd"


def main() -> int:
    wanted = sys.argv[1] if len(sys.argv) > 1 else "CSE403"

    from campus_pu.accounts import AccountStore
    from campus_pu.config import Settings
    from campus_pu.integrations import google_session as google_session_api

    settings = Settings.from_env()
    store = AccountStore(
        pathlib.Path(settings.accounts_db),
        master_key=pathlib.Path(settings.accounts_key),
    )
    try:
        user = store.get_user_by_email(STUDENT)
        blob = store.connector_for(user, "google") or {}
        data = json.loads(blob.get("secret") or "{}")
        if not data.get("cookies"):
            print("the google connector keeps no session")
            return 1
        session = google_session_api.GoogleSession.from_dict(data)
        record = store.get_record(user, "classroom") or {}
    finally:
        store.close()

    for course in record.get("courses") or []:
        name = str(course.get("name") or "")
        if wanted.lower() not in name.lower():
            continue
        course_id = str(course.get("id") or "")
        print("course:", name, "| id:", course_id)
        try:
            submissions = google_session_api.classroom_submissions(session, course_id)
        except Exception as error:  # noqa: BLE001 - reported, not raised
            print("  the submissions could not be read:", error)
            continue
        print(f"  submissions: {len(submissions)}")
        for item in submissions:
            print("   ", json.dumps(item, ensure_ascii=False)[:300])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
