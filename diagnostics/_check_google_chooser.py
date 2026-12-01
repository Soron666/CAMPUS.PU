"""Which element on the account chooser is the account, really?

The reader clicks something on Google's "choose an account" page, the
click is accepted, and the page does not move: it stays on the chooser
for ever, and the sign-in is never finished.  So the elements that hold
the address are written down -- their tag, their attributes, and the
text around them -- so that the right one can be picked.
"""

from __future__ import annotations

import json
import pathlib
import sys

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
sys.path.insert(0, str(INSTALL))

EMAIL = "241000001@student.presidency.edu.bd"


def main() -> int:
    from campus_pu.accounts import AccountStore
    from campus_pu.config import Settings
    from campus_pu.integrations import google_pages, google_session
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
    try:
        user = store.list_users()[0]
        credentials = store.connector_for(user, "google") or {}
        data = json.loads(credentials.get("secret") or "{}")
        session = google_session.GoogleSession.from_dict(data)

        with google_pages._Browser(session, str(data.get("password") or "")) as browser:
            browser._go(
                google_pages.CLASSROOM_HOME, google_pages.SETTLE_MS, google_pages.COURSE_CARD
            )
            print("address:", browser.page.url[:140])

            print("\n-- the elements that hold the address --")
            rows = browser.page.evaluate(
                """(email) => {
    var out = [];
    var all = document.querySelectorAll('*');
    for (var i = 0; i < all.length; i++) {
        var node = all[i];
        var own = '';
        for (var c = 0; c < node.childNodes.length; c++) {
            if (node.childNodes[c].nodeType === 3) own += node.childNodes[c].nodeValue;
        }
        var text = (own || '').replace(/\\s+/g, ' ').trim();
        var inner = (node.innerText || '').replace(/\\s+/g, ' ').trim();
        if (text.indexOf(email) < 0 && inner.indexOf(email) < 0) continue;
        var attrs = [];
        for (var a = 0; a < node.attributes.length; a++) {
            attrs.push(node.attributes[a].name + '=' + node.attributes[a].value.slice(0, 60));
        }
        out.push({
            tag: node.tagName,
            own: text.slice(0, 90),
            inner: inner.slice(0, 90),
            attrs: attrs.join(' ').slice(0, 260),
            clickable: node.onclick ? 'yes' : 'no',
            inList: node.tagName === 'LI' ? 'yes' : 'no'
        });
    }
    return out;
}""",
                EMAIL,
            )
            for row in rows or []:
                print("\n   tag:", row["tag"], "| clickable:", row["clickable"], "| in a list:", row["inList"])
                print("     own text:", row["own"])
                print("     inner text:", row["inner"])
                print("     attributes:", row["attrs"])

            print("\n-- every button, including the ones that are hidden --")
            buttons = browser.page.evaluate(
                """() => {
    var out = [];
    var nodes = document.querySelectorAll('button, [role="button"], input[type="submit"]');
    for (var i = 0; i < nodes.length; i++) {
        var n = nodes[i];
        out.push({
            tag: n.tagName,
            id: n.id || '',
            jsname: n.getAttribute('jsname') || '',
            aria: n.getAttribute('aria-label') || '',
            text: (n.innerText || n.value || '').replace(/\\s+/g, ' ').trim().slice(0, 40),
            shown: n.offsetParent === null ? 'hidden' : 'shown'
        });
    }
    return out;
}"""
            )
            for row in buttons or []:
                print("   ", row)

            print("\n-- what the reader's own picker finds --")
            try:
                print("   picked:", repr(browser.page.evaluate(google_pages._PICK_ACCOUNT_JS, EMAIL)))
            except Exception as error:  # noqa: BLE001
                print("   (could not be run)", error)
    finally:
        store.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
