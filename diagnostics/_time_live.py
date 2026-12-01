"""How long does a live pull of each source take?

The design question this answers: if every pull is live, a question has to
pay for the live reading of every source it needs.  So the readings have
to be timed -- a classroom read that takes half a minute is a different
thing from one that takes three seconds.
"""
from __future__ import annotations

import json
import pathlib
import sys
import time

WORKING = pathlib.Path(r"C:\Users\Rasel-HR\.minimax-agent\projects\campus-pu")
INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
sys.path.insert(0, str(WORKING))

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
    try:
        data = json.loads(connector.get("secret") or "")
    except (ValueError, TypeError):
        data = {}
    session = session_api.GoogleSession.from_dict(data) if data.get("cookies") else None
    if session is None:
        print("no google session")
        break
    password = str(data.get("password") or "")

    started = time.time()
    snapshot = google_pages.classroom_snapshot(session, password=password)
    took = time.time() - started
    print("the classroom read took %.1f seconds" % took)
    for course in snapshot.get("courses") or []:
        print("  -", course.get("name"))
        print("    assignments:", len(course.get("assignments") or []))
        print("    posts:", len(course.get("posts") or []), "| error:", str(course.get("posts_error") or "")[:80])
        for post in (course.get("posts") or [])[:3]:
            print("      *", str(post.get("title") or "")[:70], "|", str(post.get("date") or ""))
            print("        ", str(post.get("text") or "")[:120].replace("\n", " "))
    break
