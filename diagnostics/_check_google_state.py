"""Is the Google connection really connected?

The panel says **CONNECTED** and the answer says *"Google Classroom is
not connected for this account"*.  Both cannot be true, so this asks
the service the same question the page asks, and then asks the reader
what it finds when it goes to look.
"""

from __future__ import annotations

import json
import pathlib
import sys
import urllib.error
import urllib.request

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
sys.path.insert(0, str(INSTALL))
BASE = "http://127.0.0.1:8077"


def token() -> str:
    from campus_pu.accounts import AccountStore
    from campus_pu.config import Settings

    # The accounts live in one place on the machine now, and the running
    # service reads that place -- so the session is started **there**, or
    # the service is asked as a stranger.
    settings = Settings.from_env()
    store = AccountStore(
        pathlib.Path(settings.accounts_db),
        master_key=pathlib.Path(settings.accounts_key),
    )
    try:
        for user in store.list_users():
            return store.start_session(user)
    finally:
        store.close()
    return ""


def get(path: str, cookie: str) -> dict:
    request = urllib.request.Request(BASE + path)
    request.add_header("Cookie", "campus_pu_session=" + cookie)
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        return {"http_error": error.code, "body": error.read().decode("utf-8")[:400]}
    except Exception as error:  # noqa: BLE001 - reported, not raised
        return {"error": str(error)}


def main() -> int:
    cookie = token()
    if not cookie:
        print("FAILED: there is no account")
        return 1

    print("-- what the panel shows --")
    connectors = get("/me/connectors", cookie)
    print(json.dumps(connectors.get("connectors", {}), indent=2)[:1400])

    print("\n-- what is in the blob --")
    from campus_pu.accounts import AccountStore
    from campus_pu.config import Settings
    from campus_pu.api.accounts import _google_password_of

    # The accounts live in one place on the machine now, and the running
    # service reads that place -- so the session is started **there**, or
    # the service is asked as a stranger.
    settings = Settings.from_env()
    store = AccountStore(
        pathlib.Path(settings.accounts_db),
        master_key=pathlib.Path(settings.accounts_key),
    )
    try:
        for user in store.list_users():
            credentials = store.connector_for(user, "google") or {}
            payload = credentials.get("secret") or ""
            print("   the blob is", len(payload), "characters")
            print("   the account is", credentials.get("account", ""))
            print("   extra:", json.dumps(credentials.get("extra") or {})[:300])
            print("   a password is kept:", bool(_google_password_of(credentials)))
            break
    finally:
        store.close()

    print("\n-- what the reader finds when it goes to look --")
    from campus_pu.config import Settings
    from campus_pu.personal import PersonalResolver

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
        resolver = PersonalResolver(store, user)
        resolver.load()
        record = resolver.record("classroom")
        print("   notes:")
        for note in resolver.notes():
            print("     -", note)
        text = json.dumps(record, ensure_ascii=False)[:600]
        print("   the record:", text)
    except Exception as error:  # noqa: BLE001 - reported, not raised
        print("   the read failed:", type(error).__name__, error)
    finally:
        store.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
