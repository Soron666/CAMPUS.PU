"""Where does the state of a piece of work actually live?

The classwork list shows a chip that says "Completed Assignment", and the
reader does not know that word -- so the state came out empty and the
assistant said the work was "not turned in".

This dumps the row's own markup (the chip, its aria-labels and the link
to the assignment) and then opens the assignment's own page, which is
where the student saw "Turned in late".

Usage:
    python diagnostics/_find_where_the_state_lives.py "CSE403"
"""

from __future__ import annotations

import json
import pathlib
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
sys.path.insert(0, str(INSTALL))

STUDENT = "241000001@student.presidency.edu.bd"

#: The markup of one row, with the interesting parts of it kept.
_ROW_JS = r"""() => {
    var out = [];
    var nodes = document.querySelectorAll('li[data-stream-item-id]');
    for (var i = 0; i < nodes.length; i++) {
        var node = nodes[i];
        var text = (node.innerText || '').replace(/\s+/g, ' ').trim();
        if (text.indexOf('Assignment 1') < 0) continue;
        var chips = [];
        var inner = node.querySelectorAll('*');
        for (var j = 0; j < inner.length; j++) {
            var piece = (inner[j].innerText || '').replace(/\s+/g, ' ').trim();
            if (!piece || piece.length > 60) continue;
            var label = inner[j].getAttribute('aria-label') || '';
            var title = inner[j].getAttribute('title') || '';
            var cls = inner[j].className || '';
            if (label || title || /chip|label|state/i.test(String(cls))) {
                chips.push({
                    text: piece,
                    aria: label,
                    title: title,
                    cls: String(cls).slice(0, 60)
                });
            }
        }
        var links = [];
        var anchors = node.querySelectorAll('a[href]');
        for (var k = 0; k < anchors.length; k++) {
            links.push({
                href: anchors[k].getAttribute('href'),
                text: (anchors[k].innerText || '').replace(/\s+/g, ' ').trim().slice(0, 60)
            });
        }
        out.push({
            text: text,
            chips: chips,
            links: links,
            html: node.outerHTML.slice(0, 4000)
        });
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
        entries = google_pages._course_entries(browser)
        for entry in entries:
            if wanted.lower() not in str(entry.get("name", "")).lower():
                continue
            course_id = str(entry.get("id"))
            browser.open(
                google_pages.CLASSROOM_WORK.format(course=google_pages._encoded(course_id)),
                wait_for=google_pages.WORK_ITEM,
            )
            rows = browser.page.evaluate(_ROW_JS) or []
            for row in rows:
                print("=" * 70)
                print("row text:", row.get("text"))
                print("--- the chips and the labels ---")
                for chip in row.get("chips") or []:
                    print("  ", json.dumps(chip, ensure_ascii=False))
                print("--- the links ---")
                for link in row.get("links") or []:
                    print("  ", json.dumps(link, ensure_ascii=False))
                print("--- the row's own markup ---")
                print(row.get("html"))

                # And the assignment's own page, which is where the
                # student read "Turned in late".
                href = ""
                for link in row.get("links") or []:
                    if link.get("href") and "/studentwork" not in link["href"]:
                        href = link["href"]
                if not href:
                    continue
                print("--- the assignment's own page ---")
                if href.startswith("/"):
                    href = "https://classroom.google.com" + href
                browser.open(href)
                browser.page.wait_for_timeout(2500)
                body = browser.page.evaluate("() => document.body.innerText") or ""
                print(body[:1200])
            return 0
    print("no course matched", wanted)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
