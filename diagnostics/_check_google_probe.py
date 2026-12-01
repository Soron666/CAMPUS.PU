"""Where exactly does the Google read give up?

The panel says "connected", and a live read of the classroom comes back
with nothing in it.  Those two cannot both be true, so this asks the
browser directly: which page did it land on, was that page a sign-in, and
what was written on it?

Nothing here changes anything.  It only looks.
"""

from __future__ import annotations

import pathlib
import sys
import time

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
sys.path.insert(0, str(INSTALL))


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
        blob = credentials.get("secret") or ""
        print("-- the connector as the panel sees it --")
        print("   method:", credentials.get("method"))
        print("   account:", credentials.get("account"))
        print("   extra keys:", sorted((credentials.get("extra") or {}).keys()))

        import json

        data = json.loads(blob) if blob else {}
        cookies = data.get("cookies") or []
        print("   cookies kept:", len(cookies))
        print("   signed_in flag:", data.get("signed_in"))
        print("   created_at:", data.get("created_at"))
        print("   has password:", bool(data.get("password")))

        # How old is the oldest cookie, and has it expired?
        now = time.time()
        expired = 0
        nearest = None
        for cookie in cookies:
            expires = cookie.get("expires")
            if not expires:
                continue
            if expires < now:
                expired += 1
            elif nearest is None or expires < nearest:
                nearest = expires
        print("   cookies already expired:", expired)
        if nearest:
            print("   nearest expiry in", round((nearest - now) / 60, 1), "minutes")

        session = google_session.GoogleSession.from_dict(data)
        print("   has an auth cookie:", session.has_auth_cookie())

        print("\n-- what the browser sees --")
        started = time.time()
        try:
            with google_pages._Browser(session, str(data.get("password") or "")) as browser:
                print("   repaired by itself:", browser.repaired)
                browser.open(google_pages.CLASSROOM_HOME, wait_for=google_pages.COURSE_CARD)
                print("   it took", round(time.time() - started, 1), "seconds")
                print("   the address:", browser.page.url)
                try:
                    print("   the title:", browser.page.title())
                except Exception as error:  # noqa: BLE001
                    print("   the title: (could not be read)", error)
                print("   at a sign-in:", browser._at_a_sign_in())
                cards = 0
                try:
                    cards = len(browser.page.query_selector_all(google_pages.COURSE_CARD))
                except Exception as error:  # noqa: BLE001
                    print("   cards: (could not be counted)", error)
                print("   course cards on the page:", cards)
                try:
                    body = browser.page.evaluate(
                        "() => (document.body ? document.body.innerText : '') || ''"
                    )
                except Exception as error:  # noqa: BLE001
                    body = "(could not be read) " + str(error)
                body = str(body).replace("\n", " ")
                print("   the page says:", body[:400])
        except Exception as error:  # noqa: BLE001
            print("   the read failed:", type(error).__name__, error)
    finally:
        store.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
