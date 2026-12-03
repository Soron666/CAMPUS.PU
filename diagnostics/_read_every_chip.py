"""What words does Classroom use for the state of a piece of work?

One assignment read as "Completed Assignment", and the reader had no
word for it -- so the state came out empty, and the assistant said the
work was "not turned in".

This reads every row of every course and prints the chip, so that the
reader can be taught the words Classroom actually writes.

Usage:
    python diagnostics/_read_every_chip.py
"""

from __future__ import annotations

import json
import pathlib
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
sys.path.insert(0, str(INSTALL))

STUDENT = "241000001@student.presidency.edu.bd"

#: Every row of the classwork list: the chip, the title and the date.
_ROWS_JS = r"""() => {
    var out = [];
    var nodes = document.querySelectorAll('li[data-stream-item-id]');
    for (var i = 0; i < nodes.length; i++) {
        var node = nodes[i];
        var chip = node.querySelector('.PazDv');
        var title = node.querySelector('.Vu2fZd.Cx437e');
        var when = node.querySelector('.WZkEbf, .wCDkmf');
        var kind = node.getAttribute('data-stream-item-type') || '';
        out.push({
            chip: chip ? (chip.innerText || '').replace(/\s+/g, ' ').trim() : '',
            title: title ? (title.innerText || '').replace(/\s+/g, ' ').trim() : '',
            when: when ? (when.innerText || '').replace(/\s+/g, ' ').trim() : '',
            kind: kind,
            text: (node.innerText || '').replace(/\s+/g, ' ').trim().slice(0, 160)
        });
    }
    return out;
}"""


def main() -> int:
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
            print("=" * 70)
            print("course:", entry.get("name"))
            browser.open(
                google_pages.CLASSROOM_WORK.format(
                    course=google_pages._encoded(str(entry.get("id")))
                ),
                wait_for=google_pages.WORK_ITEM,
            )
            for row in browser.page.evaluate(_ROWS_JS) or []:
                print(
                    f"  chip={row.get('chip')!r:34} kind={row.get('kind')!r:4}"
                    f" title={row.get('title')!r:28} when={row.get('when')!r}"
                )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
