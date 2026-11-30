"""The server half of the cat's new life.

Three things go in:

  1. **What she can answer.**  A catalogue of it, in one place, so the
     welcome screen, her bubble and the help command cannot drift
     apart.  The commands are read from the command catalogue rather
     than written out a second time.

  2. **What is stored.**  An inventory of the cached records and the
     attached accounts of the signed-in student, and an endpoint that
     empties one of them or all of them.  Emptying a cache removes the
     copies; removing an attachment stops them coming back.

  3. **One phrase at a time.**  ``DELETE /api/memory`` could only empty
     the whole of what the student has taught.  It can now forget a
     single phrase, because a student who has taught three words does
     not want to lose the other two because one was a typo.

The files are spliced, not rewritten: the line endings in the web folder
are CRLF and they stay CRLF, and every patch is guarded by its own
marker so that running this twice changes nothing the second time.
"""

from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
PKG = ROOT / "campus_pu"


def patch(path: pathlib.Path, old: str, new: str, marker: str) -> bool:
    """One splice into one file.  True when it was made."""

    raw = path.read_bytes()
    text = raw.decode("utf-8")
    # The files are CRLF and stay CRLF: the anchors are written here
    # with plain newlines, so the file is matched with plain newlines
    # too and put back the way it was found.
    crlf = "\r\n" in text
    work = text.replace("\r\n", "\n")
    if marker in work:
        print("  already done:", path.name, marker)
        return False
    if work.count(old) != 1:
        print("  FAILED:", path.name, "the anchor was found", work.count(old), "times")
        return False
    work = work.replace(old, new)
    if crlf:
        work = work.replace("\n", "\r\n")
    path.write_bytes(work.encode("utf-8"))
    print("  patched:", path.name, marker)
    return True


# ----------------------------------------------------------------------
# accounts.py -- the inventory of what is stored
# ----------------------------------------------------------------------

STORE_OLD = """    @_serialised
    def get_record(self, user: User, key: str) -> dict[str, Any] | None:
        row = self._connection.execute(
            "SELECT payload FROM records WHERE user_id = ? AND key = ?", (user.id, key)
        ).fetchone()
        if row is None:
            return None
        import json

        try:
            return json.loads(row["payload"])
        except ValueError:
            return None


def session_cookie(token: str, *, secure: bool = False) -> str:
"""

STORE_NEW = """    @_serialised
    def get_record(self, user: User, key: str) -> dict[str, Any] | None:
        row = self._connection.execute(
            "SELECT payload FROM records WHERE user_id = ? AND key = ?", (user.id, key)
        ).fetchone()
        if row is None:
            return None
        import json

        try:
            return json.loads(row["payload"])
        except ValueError:
            return None

    @_serialised
    def list_records(self, user: User) -> list[dict[str, Any]]:
        \"\"\"Every cached record of this user, with the time it was read.

        This is the inventory the student is shown when they ask what is
        stored on the machine.  It is read from the same table the
        cached data itself lives in, so what is listed is what is really
        there -- and the key it is listed under is the key the delete
        takes, so the student can remove exactly what they can see.
        \"\"\"

        rows = self._connection.execute(
            "SELECT key, payload, fetched_at FROM records WHERE user_id = ?"
            " ORDER BY key",
            (user.id,),
        ).fetchall()
        import json

        records: list[dict[str, Any]] = []
        for row in rows:
            try:
                payload = json.loads(row["payload"])
            except ValueError:
                payload = {}
            records.append(
                {
                    "key": row["key"],
                    "payload": payload if isinstance(payload, dict) else {},
                    "fetched_at": row["fetched_at"],
                }
            )
        return records

    @_serialised
    def delete_record(self, user: User, key: str) -> bool:
        \"\"\"Throw one cached record away.  True when there was one.

        Only the copy goes.  The connection that filled it is a separate
        thing, and a student may want the copy gone without giving the
        account up.
        \"\"\"

        cursor = self._connection.execute(
            "DELETE FROM records WHERE user_id = ? AND key = ?", (user.id, key)
        )
        self._connection.commit()
        return cursor.rowcount > 0


def session_cookie(token: str, *, secure: bool = False) -> str:
"""

# ----------------------------------------------------------------------
# api/app.py -- the catalogue, the inventory, and the emptying
# ----------------------------------------------------------------------

CONSTANTS_OLD = """#: How many of the important things are announced at once.  Three is
#: enough to be worth interrupting for, and enough is better than a
#: wall.
_IMPORTANT_PER_POLL = 3
"""

CONSTANTS_NEW = """#: How many of the important things are announced at once.  Three is
#: enough to be worth interrupting for, and enough is better than a
#: wall.
_IMPORTANT_PER_POLL = 3

#: What each cached record is, in the words the student reads.  The key
#: is the record's own name in the account store, the title says what it
#: holds and the detail says where it came from.
_CACHED_SOURCES: dict[str, tuple[str, str]] = {
    "sims": ("Your SIMS record", "attendance, results, courses and fees"),
    "classroom": ("Your Google Classroom", "your courses and coursework"),
    "calendar": ("Your Google Calendar", "your events"),
    "notices": ("Notices", "announcements from your classrooms and groups"),
    "website": ("The pages you asked me to watch", "collected pages"),
    "facebook": ("The Facebook page you chose", "collected posts"),
    "whatsapp": ("Your WhatsApp groups", "the messages in them"),
    "meet": ("The last Google Meet you made", "one meeting"),
    "zoom_meeting": ("The last Zoom meeting you made", "one meeting"),
    "google_signin": ("The Google sign-in", "the sign-in that was in progress"),
    "pupa_surprise": ("Her surprise", "the one she is saving for you"),
    "pupa_activity": ("What she has been reading", "what she has already told you"),
    "chip_rotation": ("Her chip rotation", "which questions she offers"),
}

#: The titles of the connections, in the student's words.
_CONNECTOR_TITLES: dict[str, str] = {
    "sims": "SIMS",
    "google": "Google Classroom & Calendar",
    "zoom": "Zoom",
    "whatsapp": "WhatsApp",
    "website": "University website",
    "facebook": "Facebook page",
}


def _record_count(payload: dict[str, Any]) -> int:
    \"\"\"How many things a cached record holds.

    A record is a bag of lists, so the count is the size of the first
    list in it.  When there is no list, the record holds one thing.
    \"\"\"

    if not isinstance(payload, dict):
        return 0
    for value in payload.values():
        if isinstance(value, list):
            return len(value)
    return 1 if payload else 0
"""

MEMORY_OLD = """    @app.delete("/api/memory")
    def memory_clear(request: Request) -> dict[str, Any]:
        \"\"\"Forget every phrase the student has taught.\"\"\"

        user = accounts.current_user(request)
        if user is None:
            return {"phrases": [], "signed_out": True}
        memory = _talking_memory(user)
        if memory is not None:
            memory.clear()
        return {"phrases": [], "signed_out": False}
"""

MEMORY_NEW = """    @app.delete("/api/memory")
    def memory_clear(request: Request, phrase: str = "") -> dict[str, Any]:
        \"\"\"Forget one phrase the student has taught, or all of them.

        One at a time is the usual way round: a student who has taught
        PUPA three words does not want to lose the other two because one
        of them was a typo.
        \"\"\"

        user = accounts.current_user(request)
        if user is None:
            return {"phrases": [], "signed_out": True}
        memory = _talking_memory(user)
        if memory is None:
            return {"phrases": [], "signed_out": False}
        if phrase.strip():
            memory.forget(phrase.strip())
        else:
            memory.clear()
        return {"phrases": memory.summary(), "signed_out": False}
"""

ENDPOINTS_OLD = """    # -- what PUPA has been doing -----------------------------------------
"""

ENDPOINTS_NEW = """    @app.get("/api/pupa/capabilities")
    def pupa_capabilities() -> dict[str, Any]:
        \"\"\"What PUPA can answer, and what she can do.

        The page asks for this once and draws one list out of it: the
        questions about the student's own record, the questions about
        the university, and the commands.  The commands are read from
        the command catalogue rather than written out a second time, so
        the two lists cannot disagree about what PUPA can do.
        \"\"\"

        from .. import capabilities as capabilities_api
        from .. import commands as commands_api

        groups = capabilities_api.groups()
        groups.append(
            {
                "key": "commands",
                "title": "Things she can do",
                "blurb": (
                    "These are done from your own connections, and the "
                    "words are written by the service rather than by a "
                    "model."
                ),
                "items": [
                    {
                        "title": command.title,
                        "question": (
                            command.phrases[0] if command.phrases else command.name
                        ),
                        "command": command.name,
                        "needs_account": not command.public,
                        "needs_connection": False,
                    }
                    for command in commands_api.COMMANDS
                    if command.name != "help"
                ],
            }
        )
        return {"groups": groups, "tips": capabilities_api.tips()}

    @app.get("/api/pupa/cached")
    def pupa_cached(request: Request) -> dict[str, Any]:
        \"\"\"What this account has cached, and what it has attached.

        Two different things, and the student is allowed to remove
        either one:

        * the **cached** records -- the classroom, the calendar, the
          pages, the posts, the notices -- which are copies of things
          that live somewhere else;
        * the **attached** accounts -- the credentials -- which are the
          thing that is allowed to fetch those copies again.

        Emptying a cache removes what is stored.  Removing an
        attachment stops it filling up again.  The two are kept apart
        here so that a student can do one without doing the other.
        \"\"\"

        user = accounts.current_user(request)
        if user is None:
            return {"cached": [], "attached": [], "signed_out": True}
        store = accounts.store
        cached: list[dict[str, Any]] = []
        for record in store.list_records(user):
            key = record["key"]
            title, detail = _CACHED_SOURCES.get(key, (key, "a copy of something else"))
            cached.append(
                {
                    "key": key,
                    "title": title,
                    "detail": detail,
                    "count": _record_count(record["payload"]),
                    "fetched_at": record["fetched_at"],
                }
            )
        attached: list[dict[str, Any]] = []
        for name, data in sorted((user.connectors or {}).items()):
            attached.append(
                {
                    "name": name,
                    "title": _CONNECTOR_TITLES.get(name, name),
                    "account": data.get("account", ""),
                    "connected_at": data.get("connected_at", ""),
                }
            )
        return {"cached": cached, "attached": attached, "signed_out": False}

    @app.delete("/api/pupa/cached/{key}")
    def pupa_cached_clear_one(key: str, request: Request) -> dict[str, Any]:
        \"\"\"Empty one cached record.

        The connection is left alone: a student may want the copy gone
        without giving the account up.  A connected account is read
        again on the next refresh, and the interface says so rather
        than letting the student think the copy is gone for good.
        \"\"\"

        user = accounts.current_user(request)
        if user is None:
            return {"removed": False, "signed_out": True}
        removed = accounts.store.delete_record(user, key)
        return {"removed": removed, "key": key, "signed_out": False}

    @app.delete("/api/pupa/cached")
    def pupa_cached_clear_all(request: Request) -> dict[str, Any]:
        \"\"\"Empty every cached record, and keep the connections.

        This is the "clear the cache" button.  What is attached stays
        where it is, because the student asked for the copies to go and
        not for the accounts to go with them.
        \"\"\"

        user = accounts.current_user(request)
        if user is None:
            return {"removed": 0, "signed_out": True}
        store = accounts.store
        removed = 0
        for record in store.list_records(user):
            if store.delete_record(user, record["key"]):
                removed += 1
        return {"removed": removed, "signed_out": False}

    # -- what PUPA has been doing -----------------------------------------
"""


def main() -> int:
    made = 0
    made += patch(PKG / "accounts.py", STORE_OLD, STORE_NEW, "pupa-server-1")
    made += patch(PKG / "api" / "app.py", CONSTANTS_OLD, CONSTANTS_NEW, "pupa-server-2")
    made += patch(PKG / "api" / "app.py", MEMORY_OLD, MEMORY_NEW, "pupa-server-3")
    made += patch(PKG / "api" / "app.py", ENDPOINTS_OLD, ENDPOINTS_NEW, "pupa-server-4")
    print("patches made:", made)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
