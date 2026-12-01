"""Which element holds the body of a Stream post?"""
from __future__ import annotations

import json
import pathlib
import sys

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
sys.path.insert(0, str(INSTALL))

from campus_pu.accounts import AccountStore
from campus_pu.config import Settings
from campus_pu.integrations import google_pages, google_session as session_api
from campus_pu.util import ensure_ascii_stream

ensure_ascii_stream()
# The accounts live in one place on the machine now, and the running
# service reads that place -- so the session is started **there**, or
# the service is asked as a stranger.
settings = Settings.from_env()
store = AccountStore(
    pathlib.Path(settings.accounts_db),
    master_key=pathlib.Path(settings.accounts_key),
)

DESC_JS = r"""() => {
    var out = [];
    var nodes = document.querySelectorAll('div[data-stream-item-id]');
    for (var i = 0; i < nodes.length; i++) {
        var node = nodes[i];
        var text = (node.innerText || '').replace(/\s+/g, ' ').trim();
        if (text.indexOf('Syllabus') < 0) continue;
        var all = node.querySelectorAll('*');
        var rows = [];
        for (var j = 0; j < all.length; j++) {
            var el = all[j];
            var piece = (el.innerText || '').replace(/\s+/g, ' ').trim();
            if (!piece || piece.length > 700) continue;
            rows.push({
                tag: el.tagName,
                jsname: el.getAttribute('jsname') || '',
                cls: (el.className || '').toString().slice(0, 40),
                len: piece.length,
                text: piece.slice(0, 120),
            });
        }
        out.push(rows);
        break;
    }
    return out;
}"""

for user in store.list_users():
    connector = store.connector_for(user, "google") or {}
    try:
        data = json.loads(connector.get("secret") or "")
    except (ValueError, TypeError):
        data = {}
    session = session_api.GoogleSession.from_dict(data)
    password = str(data.get("password") or "")
    with google_pages._Browser(session, password) as browser:
        entries = google_pages._course_entries(browser)
        course = entries[0]
        encoded = google_pages._encoded(course["id"])
        browser.open("https://classroom.google.com/u/0/c/" + encoded)
        rows = browser.page.evaluate(DESC_JS) or []
        for row in rows:
            for item in row:
                print(item["tag"], "|", item["jsname"], "|", item["cls"], "| len", item["len"], "|", item["text"][:110])
    break
