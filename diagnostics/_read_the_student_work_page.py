"""What does the student's own work page say?

The classwork list says "Completed Assignment" for the assignment the
student handed in, and nothing at all for the two in the other course.
The student's own page says "Turned in late".

This opens the "View your work" page of a course -- one page for the
whole course -- and prints what it says about each piece of work.

Usage:
    python diagnostics/_read_the_student_work_page.py "CSE403"
"""

from __future__ import annotations

import json
import pathlib
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
sys.path.insert(0, str(INSTALL))

STUDENT = "241337037@student.presidency.edu.bd"

#: The link to the student's own work, wherever the page puts it.
_LINK_JS = r"""() => {
    var out = [];
    var anchors = document.querySelectorAll('a[href], [role="link"], [jsname]');
    for (var i = 0; i < anchors.length; i++) {
        var node = anchors[i];
        var text = (node.innerText || '').replace(/\s+/g, ' ').trim();
        if (text && text.length < 40 && /your work|view your/i.test(text)) {
            out.push({
                tag: node.tagName,
                text: text,
                href: node.getAttribute('href') || '',
                aria: node.getAttribute('aria-label') || ''
            });
        }
    }
    return out;
}"""


def main() -> int:
    wanted = sys.argv[1] if len(sys.argv) > 1 else "CSE403"

    from campus_pu.accounts import AccountStore
    from campus_pu.config import Settings
    from campus_pu.integrations import google_pages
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
    finally:
        store.close()

    with google_pages._Browser(session, data.get("password", "")) as browser:
        for entry in google_pages._course_entries(browser):
            if wanted.lower() not in str(entry.get("name", "")).lower():
                continue
            browser.open(
                google_pages.CLASSROOM_WORK.format(
                    course=google_pages._encoded(str(entry.get("id")))
                ),
                wait_for=google_pages.WORK_ITEM,
            )
            links = browser.page.evaluate(_LINK_JS) or []
            print("the links to the student's own work:")
            for link in links:
                print("  ", json.dumps(link, ensure_ascii=False))

            href = ""
            for link in links:
                if link.get("href"):
                    href = link["href"]
            if not href:
                print("no link to the student's own work")
                continue
            if href.startswith("/"):
                href = "https://classroom.google.com" + href
            print("opening", href)
            browser.open(href)
            browser.page.wait_for_timeout(3000)
            body = browser.page.evaluate("() => document.body.innerText") or ""
            print("--- the page ---")
            print(body[:4000])
            return 0
    print("no course matched", wanted)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
