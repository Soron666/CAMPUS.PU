"""Can a classroom really be added, switched to and taken away?

The unit tests cover the routes against the application.  This covers
the whole path on the **live** service: the cookie, the session, the
JSON the browser sends and the answer it gets back.

The student it adds is a made-up one, and it is taken away again in
the same minute: the list at the end has to be the list that was there
at the start.

Usage:
    python diagnostics/_check_the_classroom_works.py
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
STUDENT = "241000001@student.presidency.edu.bd"
TEST_EMAIL = "classroom-check@student.presidency.edu.bd"


def session_cookie() -> str:
    from campus_pu.accounts import AccountStore
    from campus_pu.config import Settings

    settings = Settings.from_env()
    store = AccountStore(
        pathlib.Path(settings.accounts_db),
        master_key=pathlib.Path(settings.accounts_key),
    )
    try:
        user = store.get_user_by_email(STUDENT)
        return store.start_session(user)
    finally:
        store.close()


def call(path: str, session: str, body: dict | None = None, method: str = "GET"):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    request = urllib.request.Request(
        BASE + path,
        data=data,
        method=method,
        headers={
            "Content-Type": "application/json",
            "Cookie": f"campus_pu_session={session}",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return response.status, json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        return error.code, json.loads(error.read().decode("utf-8") or "{}")


def main() -> int:
    session = session_cookie()
    print("signed in as", STUDENT)

    status, before = call("/me/accounts", session)
    print("\n-- the list as it was --")
    print("  ", status, [person["email"] for person in before["accounts"]])
    print("   may manage:", before["may_manage"], "| owner:", before["owner"])

    status, added = call(
        "/me/accounts",
        session,
        {
            "name": "Classroom Check",
            "email": TEST_EMAIL,
            "password": "classroom-check-password",
        },
        "POST",
    )
    print("\n-- adding a student --")
    print("  ", status, added.get("user", {}).get("email"), "|", added.get("notes"))
    student_id = added.get("user", {}).get("id")

    status, me = call("/me", session)
    print("\n-- who is signed in now --")
    print("  ", status, me.get("user", {}).get("email"))

    status, switched = call(f"/me/accounts/{student_id}/switch", session, {}, "POST")
    print("\n-- switching to the owner --")
    print("  ", status, switched.get("user", {}).get("email"))

    status, after = call("/me/accounts", session)
    print("\n-- the list with the student on it --")
    print("  ", status, [person["email"] for person in after["accounts"]])

    status, removed = call(f"/me/accounts/{student_id}", session, None, "DELETE")
    print("\n-- taking the student away --")
    print("  ", status, removed)

    status, final = call("/me/accounts", session)
    print("\n-- the list at the end --")
    print("  ", status, [person["email"] for person in final["accounts"]])
    print("   the list is the list it was:",
          [person["email"] for person in final["accounts"]]
          == [person["email"] for person in before["accounts"]])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
