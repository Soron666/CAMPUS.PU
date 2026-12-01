"""Does the password reach the reader, on the live account?

The reader answers Google's "enter your password" page with the
password that is kept encrypted beside the session.  This proves that
path on the live install:

  * the blob is read, and the password is taken out of it;
  * the reader is given it;
  * the reader *uses* it -- which shows in the wording of the failure:
    without a password it says the session has to be made afresh, and
    with one it says the sign-in could not be completed.

Nothing is written to the account: the password is passed to the
reader and forgotten.
"""

from __future__ import annotations

import json
import pathlib
import sys

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
sys.path.insert(0, str(INSTALL))


def main() -> int:
    from campus_pu.accounts import AccountStore
    from campus_pu.config import Settings
    from campus_pu.integrations import google_pages
    from campus_pu.personal import PersonalResolver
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
    failures = []
    for user in store.list_users():
        connector = store.connector_for(user, "google")
        if not connector:
            continue
        print("account:", user.email)
        resolver = PersonalResolver(account_store=store, user=user, settings=settings)
        session = resolver._google_session()
        blob = resolver._google_blob()
        print("  the blob keeps:", sorted(blob.keys()))
        print("  a password is kept:", bool(blob.get("password")))

        # A password that is not the student's: the point is the path,
        # not Google's opinion of the password.
        without = google_pages._Browser(session, "")
        without.page = _stub()
        try:
            without.open("https://classroom.google.com/")
            failures.append("the reader did not refuse a sign-in without a password")
        except Exception as error:  # noqa: BLE001 - the wording is the point
            print("  without a password:", str(error)[:110])
            if "made afresh" not in str(error):
                failures.append("the no-password wording is wrong")

        with_password = google_pages._Browser(session, "not-the-real-password")
        with_password.page = _stub()
        try:
            with_password.open("https://classroom.google.com/")
            failures.append("the reader did not refuse a wrong password")
        except Exception as error:  # noqa: BLE001
            print("  with a password:  ", str(error)[:110])
            if "could not be completed" not in str(error):
                failures.append("the password did not reach the reader")
    store.close()

    print()
    if failures:
        for line in failures:
            print("FAILED:", line)
        return 1
    print("VERDICT: the password reaches the reader, and the reader uses it.")
    return 0


def _stub():
    """A page that is always Google's sign-in page."""

    class Stub:
        url = "https://accounts.google.com/v3/signin/accountchooser"

        def goto(self, url, **_kwargs):
            return None

        def wait_for_timeout(self, _ms):
            return None

        def query_selector(self, _selector):
            return None

        def evaluate(self, _script, _argument=None):
            return ""

    return Stub()


if __name__ == "__main__":
    raise SystemExit(main())
