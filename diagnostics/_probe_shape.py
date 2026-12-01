"""What does each Stream item hold?

The post has to be read apart: the header (who posted it, when), the
title, the body -- and the page's own furniture (the options button, the
comment box) is not a post.  This prints the shape of every item so the
reader can be written against it.
"""
from __future__ import annotations

import json
import pathlib
import sys

WORKING = pathlib.Path(r"C:\Users\Rasel-HR\.minimax-agent\projects\campus-pu")
INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
sys.path.insert(0, str(WORKING))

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
        var h2 = node.querySelector('h2');
        var bold = node.querySelector('b');
        var body = '';
        var all = node.querySelectorAll('*');
        for (var j = 0; j < all.length; j++) {
            var piece = (all[j].innerText || '').replace(/\s+/g, ' ').trim();
            if (!piece || piece.length <= body.length) continue;
            if (piece.indexOf('more_vert') >= 0) continue;
            if (piece.indexOf('Add comment') >= 0) continue;
            body = piece;
        }
        out.push({
            type: node.getAttribute('data-stream-item-type') || '',
            text: text.slice(0, 110),
            h2: h2 ? (h2.innerText || '').replace(/\s+/g, ' ').trim() : '',
            bold: bold ? (bold.innerText || '').replace(/\s+/g, ' ').trim() : '',
            body: body.slice(0, 110),
            bodyLen: body.length,
        });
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
            if "437" not in str(course.get("name") or ""):
                continue
            encoded = google_pages._encoded(course["id"])
            browser.open("https://classroom.google.com/u/0/c/" + encoded)
            rows = browser.page.evaluate(SHAPE_JS) or []
            print("== the course:", course.get("name"), "| items:", len(rows))
            for row in rows:
                print("  type=%-14s h2=%-40s" % (row["type"][:14], row["h2"][:40]))
                print("      bold=%-46s" % row["bold"][:46])
                print("      body(%d)=%s" % (row["bodyLen"], row["body"][:100]))
                print("      text=%s" % row["text"][:100])
    break
