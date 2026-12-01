"""Can the live Google session read the classroom right now?"""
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
for user in store.list_users():
    connector = store.connector_for(user, "google") or {}
    blob = connector.get("secret") or ""
    try:
        data = json.loads(blob)
    except (ValueError, TypeError):
        data = {}
    print("the blob's keys:", sorted(data.keys()))
    print("a password is kept:", bool(data.get("password")))
    session = session_api.GoogleSession.from_dict(data) if data.get("cookies") else None
    if session is None:
        print("there is no session in the blob")
        break
    try:
        snapshot = google_pages.classroom_snapshot(session, password=str(data.get("password") or ""))
        courses = snapshot.get("courses") or []
        print("courses:", len(courses))
        for course in courses[:6]:
            print("  -", course.get("name"), "|", course.get("section"),
                  "|", len(course.get("assignments") or []), "assignment(s)",
                  "|", str(course.get("error") or "")[:100])
    except Exception as error:
        print("the live read failed:", type(error).__name__, str(error)[:300])
    break
