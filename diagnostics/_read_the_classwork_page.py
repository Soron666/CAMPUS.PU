"""What does the Classwork page actually say about CSE403.17?

The student showed Classroom saying "Turned in late" with a file
attached, and CAMPUS.PU answered that the assignment "was not turned
in".  The stored record had an **empty** state for it, so the reader
never saw the word.

This opens the same page the reader opens and prints what is really
there: the rows, the text of each row, and every piece of text on the
page that looks like a state.

Usage:
    python diagnostics/_read_the_classwork_page.py "CSE403"
"""

from __future__ import annotations

import pathlib
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
sys.path.insert(0, str(INSTALL))

STUDENT = "241337037@student.presidency.edu.bd"

#: The words the page uses for what the student has done with a piece
#: of work.  Every one of them is looked for on the page, wherever it
#: sits.
STATES = (
    "turned in",
    "not turned in",
    "missing",
    "graded",
    "late",
    "returned",
    "resubmitted",
    "draft",
    "excused",
)


def main() -> int:
    wanted = sys.argv[1] if len(sys.argv) > 1 else "CSE403"

    from campus_pu.accounts import AccountStore
    from campus_pu.config import Settings
    from campus_pu.integrations import google_pages

    settings = Settings.from_env()
    store = AccountStore(
        pathlib.Path(settings.accounts_db),
        master_key=pathlib.Path(settings.accounts_key),
    )
    try:
        user = store.get_user_by_email(STUDENT)
        blob = store.connector_for(user, "google") or {}
        import json

        data = json.loads(blob.get("secret") or "{}")
        if not data.get("cookies"):
            print("the google connector keeps no session")
            return 1
        from campus_pu.integrations import google_session as google_session_api

        session = google_session_api.GoogleSession.from_dict(data)
    finally:
        store.close()

    with google_pages._Browser(session, data.get("password", "")) as browser:
        entries = google_pages._course_entries(browser)
        for entry in entries:
            if wanted.lower() not in str(entry.get("name", "")).lower():
                continue
            print("=" * 70)
            print("course:", entry.get("name"), "| id:", entry.get("id"))
            browser.open(
                google_pages.CLASSROOM_WORK.format(
                    course=google_pages._encoded(entry["id"])
                ),
                wait_for=google_pages.WORK_ITEM,
            )
            page = browser.page
            body = page.evaluate("() => document.body.innerText") or ""
            print("--- the whole page (first 3000 characters) ---")
            print(body[:3000])

            print("--- the rows the reader sees ---")
            items = page.evaluate(google_pages._WORK_JS) or []
            for item in items:
                print("=" * 60)
                print("text  :", str(item.get("text"))[:300])
                print("blocks:", item.get("blocks"))

            print("--- every word on the page that is a state ---")
            lowered = body.lower()
            for state in STATES:
                if state in lowered:
                    print(f"  {state!r}: {lowered.count(state)} time(s)")
            return 0
    print("no course matched", wanted)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
