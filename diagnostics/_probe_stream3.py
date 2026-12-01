"""The shape of one Stream post, in the live Classroom."""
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

SHAPE_JS = r"""() => {
    var out = [];
    var nodes = document.querySelectorAll('div[data-stream-item-id]');
    for (var i = 0; i < nodes.length; i++) {
        var node = nodes[i];
        var text = (node.innerText || '').replace(/\s+/g, ' ').trim();
        if (!text || text.length < 40) continue;
        if (text.indexOf('Class Test') < 0 && text.indexOf('Syllabus') < 0) continue;
        var kids = [];
        var children = node.children;
        for (var k = 0; k < children.length; k++) {
            var child = children[k];
            kids.push({
                tag: child.tagName,
                jsname: child.getAttribute('jsname') || '',
                cls: (child.className || '').toString().slice(0, 60),
                text: (child.innerText || '').replace(/\s+/g, ' ').trim().slice(0, 400),
            });
        }
        out.push({text: text.slice(0, 500), children: kids});
        if (out.length >= 2) break;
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
        for course in entries:
            encoded = google_pages._encoded(course["id"])
            browser.open("https://classroom.google.com/u/0/c/" + encoded)
            shape = browser.page.evaluate(SHAPE_JS) or []
            print("=== ", course["name"], "->", len(shape), "item(s) with a body")
            for item in shape:
                print("  the whole item:", item["text"][:300])
                for child in item["children"]:
                    print("     -", child["tag"], child["jsname"], "|", child["text"][:220])
            if shape:
                break
    break
