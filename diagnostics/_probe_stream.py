"""Where is the Stream, in the live Classroom?"""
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

LINKS_JS = r"""() => {
    var out = [];
    var links = document.querySelectorAll('a[href*="classroom.google.com"]');
    for (var i = 0; i < links.length; i++) {
        var text = (links[i].innerText || '').replace(/\s+/g, ' ').trim();
        if (!text || text.length > 40) continue;
        out.push({text: text, href: links[i].getAttribute('href')});
    }
    return out;
}"""

ITEMS_JS = r"""() => {
    var out = [];
    var nodes = document.querySelectorAll('[data-stream-item-id]');
    for (var i = 0; i < nodes.length; i++) {
        var node = nodes[i];
        var text = (node.innerText || '').replace(/\s+/g, ' ').trim();
        out.push({
            tag: node.tagName,
            type: node.getAttribute('data-stream-item-type') || '',
            id: node.getAttribute('data-stream-item-id') || '',
            text: text.slice(0, 300),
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
        course = entries[0]
        print("the course:", course["name"], "| id:", course["id"])
        browser.open(google_pages.CLASSROOM_WORK.format(course=google_pages._encoded(course["id"])))
        links = browser.page.evaluate(LINKS_JS) or []
        print("the links on the classwork page:")
        for link in links[:14]:
            print("   ", link["text"], "->", link["href"][:110])
        # Now the course page itself, which is the Stream.
        browser.open("https://classroom.google.com/w/" + google_pages._encoded(course["id"]))
        items = browser.page.evaluate(ITEMS_JS) or []
        print("\nthe stream items on the course page:", len(items))
        for item in items[:6]:
            print("   -", item["tag"], "|", item["type"], "|", item["text"][:160])
    break
