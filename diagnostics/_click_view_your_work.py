"""What does the panel behind "View your work" say?

The classwork list says "Completed Assignment" for the work the student
handed in, and nothing at all for two assignments in another course.
"View your work" opens a panel in the same page, and that panel is where
Classroom says what the student has done with each piece of work.

This clicks it and prints what comes up.

Usage:
    python diagnostics/_click_view_your_work.py "CSE403"
"""

from __future__ import annotations

import json
import pathlib
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
sys.path.insert(0, str(INSTALL))

STUDENT = "241337037@student.presidency.edu.bd"

#: The panel's own text: every row it holds, with the state it says.
_PANEL_JS = r"""() => {
    var body = document.body.innerText || '';
    var out = {full: body.slice(0, 4000), rows: []};
    var rows = document.querySelectorAll('[role="listitem"], li');
    for (var i = 0; i < rows.length; i++) {
        var text = (rows[i].innerText || '').replace(/\s+/g, ' ').trim();
        if (text && text.length < 300) out.rows.push(text);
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
            clicked = browser.page.evaluate(
                """() => {
                    const nodes = Array.from(document.querySelectorAll('span, div, button, a'));
                    const node = nodes.find(function (n) {
                        return /view your work/i.test((n.textContent || '').trim())
                            && (n.textContent || '').trim().length < 30;
                    });
                    if (!node) return false;
                    node.click();
                    return true;
                }"""
            )
            print("clicked:", clicked)
            browser.page.wait_for_timeout(3000)
            panel = browser.page.evaluate(_PANEL_JS) or {}
            print("--- the page after the click ---")
            print(panel.get("full"))
            print("--- the rows ---")
            for row in panel.get("rows") or []:
                print("  ", row)
            return 0
    print("no course matched", wanted)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
