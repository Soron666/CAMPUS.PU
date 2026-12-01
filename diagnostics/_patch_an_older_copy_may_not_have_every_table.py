"""An older copy's database may not have every table.

One of the copies on this machine was made before the chats were kept
in the account, so its database has no ``conversations`` table at all
-- and the migration asked it for one and stopped.  The tables are
asked about first, and what is not there is simply not moved.
"""

from __future__ import annotations

import pathlib

ACCOUNTS = pathlib.Path(
    r"C:\Users\Rasel-HR\.minimax-agent\projects\campus-pu\campus_pu\accounts.py"
)

EDITS: list[tuple[str, str]] = [
    (
        '''    legacy = sqlite3.connect(f"file:{legacy_db}?mode=ro", uri=True)
    legacy.row_factory = sqlite3.Row
    try:
''',
        '''    legacy = sqlite3.connect(f"file:{legacy_db}?mode=ro", uri=True)
    legacy.row_factory = sqlite3.Row
    try:
        # An older copy's database may not have every table: one of
        # them was made before the chats were kept in the account.  So
        # the tables are asked about first, and what is not there is
        # simply not moved.
        tables = {
            str(row["name"])
            for row in legacy.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            ).fetchall()
        }
''',
    ),
    (
        '''            for conversation in legacy.execute(
                "SELECT session_id, title, payload, created_at, updated_at"
                " FROM conversations WHERE user_id = ?",
                (person["id"],),
            ).fetchall():
''',
        '''            for conversation in (
                legacy.execute(
                    "SELECT session_id, title, payload, created_at, updated_at"
                    " FROM conversations WHERE user_id = ?",
                    (person["id"],),
                ).fetchall()
                if "conversations" in tables
                else []
            ):
''',
    ),
    (
        '''            for record in legacy.execute(
                "SELECT key, payload, fetched_at FROM records WHERE user_id = ?",
                (person["id"],),
            ).fetchall():
''',
        '''            for record in (
                legacy.execute(
                    "SELECT key, payload, fetched_at FROM records WHERE user_id = ?",
                    (person["id"],),
                ).fetchall()
                if "records" in tables
                else []
            ):
''',
    ),
    (
        '''            for session in legacy.execute(
                "SELECT token_hash, created_at, expires_at FROM sessions WHERE user_id = ?",
                (person["id"],),
            ).fetchall():
''',
        '''            for session in (
                legacy.execute(
                    "SELECT token_hash, created_at, expires_at FROM sessions"
                    " WHERE user_id = ?",
                    (person["id"],),
                ).fetchall()
                if "sessions" in tables
                else []
            ):
''',
    ),
    (
        '''        people = legacy.execute(
            "SELECT id, name, email, password, created_at, last_login_at FROM users"
        ).fetchall()
''',
        '''        people = (
            legacy.execute(
                "SELECT id, name, email, password, created_at, last_login_at"
                " FROM users"
            ).fetchall()
            if "users" in tables
            else []
        )
''',
    ),
    (
        '''            for connector in legacy.execute(
                "SELECT name, secret, account, extra, connected_at FROM connectors"
                " WHERE user_id = ?",
                (person["id"],),
            ).fetchall():
''',
        '''            for connector in (
                legacy.execute(
                    "SELECT name, secret, account, extra, connected_at FROM connectors"
                    " WHERE user_id = ?",
                    (person["id"],),
                ).fetchall()
                if "connectors" in tables
                else []
            ):
''',
    ),
]


def patch(path: pathlib.Path, edits: list[tuple[str, str]]) -> bool:
    raw = path.read_bytes()
    crlf = raw.count(b"\r\n") > raw.count(b"\n") / 2
    text = raw.decode("utf-8").replace("\r\n", "\n")
    for old, new in edits:
        if old not in text:
            print(f"{path.name}: NOT FOUND -- {old.splitlines()[0][:70]}")
            return False
        text = text.replace(old, new, 1)
    out = text.replace("\n", "\r\n") if crlf else text
    path.write_bytes(out.encode("utf-8"))
    print(f"{path.name}: patched ({len(edits)} edits)")
    return True


if __name__ == "__main__":
    raise SystemExit(0 if patch(ACCOUNTS, EDITS) else 1)
