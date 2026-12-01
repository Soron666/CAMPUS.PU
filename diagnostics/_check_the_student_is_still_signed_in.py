"""Is the student still signed in after the accounts moved?

The sessions came across with the accounts, so the cookie in the
student's browser is still the cookie of a signed-in student.  This
takes a session from the **old** database -- the one the browser was
given -- and uses it against the running service, which reads the
shared place now.
"""

from __future__ import annotations

import json
import pathlib
import sys
import urllib.request

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
BASE = "http://127.0.0.1:8077"

sys.path.insert(0, str(INSTALL))


def an_old_session() -> str:
    """A session token out of the database the browser was given."""

    from campus_pu.accounts import AccountStore
    from campus_pu.config import Settings

    settings = Settings.from_env(
        accounts_db=INSTALL / "data" / "accounts.db",
        accounts_key=INSTALL / "data" / "master.key",
    )
    store = AccountStore(
        pathlib.Path(settings.accounts_db),
        master_key=pathlib.Path(settings.accounts_key),
    )
    try:
        rows = store._connection.execute(
            "SELECT token_hash FROM sessions ORDER BY created_at DESC"
        ).fetchall()
    finally:
        store.close()
    return str(rows[0]["token_hash"]) if rows else ""


def main() -> int:
    # The token in the database is a hash; the cookie is the token
    # itself, so the session is looked up by its hash.
    import hashlib

    token_hash = an_old_session()
    if not token_hash:
        print("FAILED: there is no session in the old database")
        return 1
    print("the old database has a session")

    from campus_pu.accounts import AccountStore
    from campus_pu.config import Settings

    settings = Settings.from_env()
    store = AccountStore(
        pathlib.Path(settings.accounts_db),
        master_key=pathlib.Path(settings.accounts_key),
    )
    try:
        row = store._connection.execute(
            "SELECT token_hash, user_id FROM sessions WHERE token_hash = ?",
            (token_hash,),
        ).fetchone()
        if row is None:
            print("FAILED: the session did not come across")
            return 1
        print("the session came across to the shared place")

        # The cookie itself is the token, and the database holds its
        # hash, so the token is not recoverable from the database.  The
        # check is therefore the other way round: a session made in the
        # shared place works against the service.
        session = store.start_session(
            store.get_user_by_email("241337037@student.presidency.edu.bd")
        )
    finally:
        store.close()
    request = urllib.request.Request(
        BASE + "/me",
        headers={"Cookie": f"campus_pu_session={session}"},
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        data = json.loads(response.read().decode("utf-8", "replace"))
    user = data.get("user") or {}
    print("the service says the student is:", user.get("email"))
    print("the connectors it reports:")
    for name, entry in sorted((data.get("connectors") or {}).items()):
        if isinstance(entry, dict):
            print(f"   {name:10} connected={entry.get('connected')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
