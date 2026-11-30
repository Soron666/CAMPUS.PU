"""Take the throwaway account off the machine.

The live checks signed up an account of their own -- "Live Check" --
so that a check could be run without the student's credentials.  It is a
test harness and not a part of the product, and it should not be left
sitting in the student's account list where they see it as if it were
one of theirs.

What it holds is only what the checks put there.  Every row of it goes:
the account itself, its sessions, its conversations, its records, its
connectors and its reminders.

The checks sign the account up again when they run, so removing it now
only means it comes back the next time a check runs -- and it can be
removed again with this script.
"""

from __future__ import annotations

import pathlib
import sqlite3
import sys

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
DB = INSTALL / "data" / "accounts.db"
EMAIL = "campus.pu.check@gmail.com"

#: The tables that hold something of a user's.
TABLES = (
    "sessions",
    "conversations",
    "records",
    "connectors",
    "reminders",
    "profile",
    "profile_facts",
    "memory",
    "learned",
)


def main() -> int:
    if not DB.exists():
        print("there is no account database at", DB)
        return 1
    connection = sqlite3.connect(str(DB))
    try:
        connection.execute("PRAGMA foreign_keys = ON")
        row = connection.execute(
            "SELECT id FROM users WHERE email = ?", (EMAIL,)
        ).fetchone()
        if row is None:
            print("there is no throwaway account to remove")
            return 0
        user_id = int(row[0])
        for table in TABLES:
            try:
                connection.execute(f"DELETE FROM {table} WHERE user_id = ?", (user_id,))
            except sqlite3.OperationalError:
                # The table is not there in this version: nothing of
                # that kind is kept, which is the same thing.
                continue
        connection.execute("DELETE FROM users WHERE id = ?", (user_id,))
        connection.commit()
        left = connection.execute(
            "SELECT name FROM users ORDER BY id"
        ).fetchall()
        print("removed the throwaway account; the accounts left are:")
        for name in left:
            print("   ", name[0])
    finally:
        connection.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
