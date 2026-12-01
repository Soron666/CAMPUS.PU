"""Where is the Stream tab, in the live Classroom?"""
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

TABS_JS = r"""() => {
    var out = [];
    var nodes = document.querySelectorAll('[role="tab"], [role="link"], [jsname]');
    for (var i = 0; i < nodes.length; i++) {
        var node = nodes[i];
        var text = (node.innerText || '').replace(/\s+/g, ' ').trim();
        if (text !== 'Stream' && text !== 'Classwork' && text !== 'People') continue;
        out.push({
            tag: node.tagName,
            role: node.getAttribute('role') || '',
            jsname: node.getAttribute('jsname') || '',
            href: node.getAttribute('href') || '',
            aria: node.getAttribute('aria-label') || '',
        });
    }
    return out;
}"""

ITEMS_JS = r"""() => {
    var out = [];
    var selectors = ['li[data-stream-item-id]', 'div[data-stream-item-id]', '[role="article"]', 'article'];
    for (var s = 0; s < selectors.length; s++) {
        var nodes = document.querySelectorAll(selectors[s]);
        for (var i = 0; i < nodes.length; i++) {
            var node = nodes[i];
            var text = (node.innerText || '').replace(/\s+/g, ' ').trim();
            if (!text) continue;
            out.push({
                selector: selectors[s],
                tag: node.tagName,
                type: node.getAttribute('data-stream-item-type') || '',
                text: text.slice(0, 240),
            });
        }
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
        print("the course:", course["name"], "| encoded:", encoded)
        browser.open(google_pages.CLASSROOM_WORK.format(course=encoded))
        tabs = browser.page.evaluate(TABS_JS) or []
        print("the tabs on the classwork page:")
        for tab in tabs[:10]:
            print("   ", tab)
        browser.open("https://classroom.google.com/u/3/c/" + encoded)
        print("\nthe url now:", browser.page.url)
        items = browser.page.evaluate(ITEMS_JS) or []
        print("the items:", len(items))
        for item in items[:8]:
            print("   -", item["selector"], "|", item["type"], "|", item["text"][:150])
    break
