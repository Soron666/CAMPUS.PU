"""What does Google actually ask for, when the session has gone old?

The silent re-sign-in failed with "the sign-in could not be completed",
and there are four different ways that can happen:

* the password is refused;
* Google asks something the reader does not know how to answer;
* Google puts a CAPTCHA in front of it;
* the page the reader is looking at is not the page it thinks it is.

So the flow is walked through by hand, one step at a time, and what is on
the page at each step is written down.  Nothing is changed by this: the
password is filled exactly as the reader fills it.
"""

from __future__ import annotations

import json
import pathlib
import sys
import time

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
sys.path.insert(0, str(INSTALL))


def describe(browser, label: str) -> None:
    """Write down what the page holds, so the step can be judged."""
    page = browser.page
    try:
        url = page.url
    except Exception as error:  # noqa: BLE001
        url = f"(could not be read) {error}"
    print(f"\n   -- {label} --")
    print("      address:", url[:160])
    try:
        print("      title:", str(page.title())[:120])
    except Exception:  # noqa: BLE001
        pass
    try:
        inputs = page.evaluate(
            "() => {"
            "  var out = [];"
            "  var nodes = document.querySelectorAll('input, textarea');"
            "  for (var i = 0; i < nodes.length; i++) {"
            "    var n = nodes[i];"
            "    out.push([n.tagName, n.type || '', n.name || '', n.id || '',"
            "      (n.getAttribute('aria-label') || ''), (n.placeholder || ''),"
            "      n.offsetParent === null ? 'hidden' : 'shown'].join('|'));"
            "  }"
            "  return out;"
            "}"
        )
        for row in inputs or []:
            print("      input:", row)
    except Exception as error:  # noqa: BLE001
        print("      inputs: (could not be read)", error)
    try:
        buttons = page.evaluate(
            "() => {"
            "  var out = [];"
            "  var nodes = document.querySelectorAll('button, [role=\"button\"], a[role=\"button\"]');"
            "  for (var i = 0; i < nodes.length; i++) {"
            "    var t = (nodes[i].innerText || nodes[i].textContent || '').replace(/\\s+/g, ' ').trim();"
            "    if (!t || t.length > 60) continue;"
            "    out.push(t);"
            "  }"
            "  return out;"
            "}"
        )
        print("      buttons:", buttons)
    except Exception as error:  # noqa: BLE001
        print("      buttons: (could not be read)", error)
    try:
        body = str(
            page.evaluate("() => (document.body ? document.body.innerText : '') || ''")
        ).replace("\n", " ")
        print("      the page says:", body[:500])
    except Exception as error:  # noqa: BLE001
        print("      the page says: (could not be read)", error)


def main() -> int:
    from campus_pu.accounts import AccountStore
    from campus_pu.config import Settings
    from campus_pu.integrations import google_pages, google_session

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
        password = str(data.get("password") or "")

        with google_pages._Browser(session, password) as browser:
            print("-- step 0: the classroom, with the old session --")
            browser._go(
                google_pages.CLASSROOM_HOME, google_pages.SETTLE_MS, google_pages.COURSE_CARD
            )
            describe(browser, "after the classroom was opened")
            print("      at a sign-in:", browser._at_a_sign_in())

            print("\n-- step 1: the reader tries to answer Google --")
            for attempt in range(1, 6):
                if not browser._at_a_sign_in():
                    print(f"   attempt {attempt}: not a sign-in any more -- done")
                    break
                print(f"   attempt {attempt}:")
                answered = browser._answer_one_step()
                print("      the reader answered it:", answered)
                describe(browser, f"after attempt {attempt}")
                if not answered:
                    print("      the reader cannot answer this page")
                    break
                time.sleep(1)

            print("\n-- step 2: can the classroom be read now? --")
            print("      at a sign-in:", browser._at_a_sign_in())
            try:
                cards = browser.page.query_selector_all(google_pages.COURSE_CARD)
                print("      course cards:", len(cards))
            except Exception as error:  # noqa: BLE001
                print("      course cards: (could not be counted)", error)
    finally:
        store.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
