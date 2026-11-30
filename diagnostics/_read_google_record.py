"""What does the account store hold about the last Google sign-in?

A small reading of the live store, so that what the panel should be
showing can be compared with what is actually in the database.
"""

from __future__ import annotations

import pathlib
import sqlite3
import sys

DB = pathlib.Path(
    sys.argv[1]
    if len(sys.argv) > 1
    else r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU\data\accounts.db"
)


def main() -> int:
    print("db:", DB, DB.exists())
    con = sqlite3.connect("file:%s?mode=ro" % DB.as_posix(), uri=True)
    rows = con.execute(
        "SELECT user_id, key, payload, fetched_at FROM records"
        " WHERE key LIKE '%google%' ORDER BY user_id, key"
    ).fetchall()
    if not rows:
        print("no google records at all")
    for user_id, key, payload, fetched_at in rows:
        print("user", user_id, "|", key, "|", fetched_at)
        print("   ", payload[:400])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
