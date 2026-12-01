"""What does the shared accounts place hold right now?

The bundle verification makes an account ("Bundle Check") in the extracted
copy.  Before the accounts moved to one place per machine, that account
landed in the extracted copy's own database and vanished with the
temporary folder.  Now the extracted copy shares the machine's accounts,
so the check must be shown to have left nothing behind.

This lists the accounts, their connectors and their conversations, so it
is visible whether the check has been writing into the student's own
place.
"""

from __future__ import annotations

import pathlib
import sqlite3
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

DB = pathlib.Path(r"C:\Users\Rasel-HR\AppData\Local\CAMPUS.PU\accounts.db")


def main() -> int:
    print("the shared place:", DB.parent)
    for name in ("accounts.db", "master.key", "llm.json"):
        path = DB.parent / name
        print(f"  {name}: {'here' if path.exists() else 'absent'}"
              f"{'  ' + str(path.stat().st_size) + ' bytes' if path.exists() else ''}")
    if not DB.exists():
        print("no accounts db yet")
        return 0

    con = sqlite3.connect(str(DB))
    con.row_factory = sqlite3.Row
    cur = con.cursor()
    cur.execute("select name from sqlite_master where type='table' order by name")
    tables = [row["name"] for row in cur.fetchall()]
    print("\ntables:", tables)

    if "users" in tables:
        cur.execute("select id, email, name from users order by id")
        users = cur.fetchall()
        print(f"\naccounts ({len(users)}):")
        for row in users:
            print(f"  #{row['id']}  {row['email']}  {row['name']}")

    if "connectors" in tables:
        cur.execute("select * from connectors")
        rows = cur.fetchall()
        print(f"\nconnectors ({len(rows)}):")
        for row in rows:
            data = dict(row)
            keep = {k: v for k, v in data.items()
                    if k in ("id", "user_id", "kind", "connected_at", "label", "status")}
            print("  ", keep)

    if "conversations" in tables:
        cur.execute("select count(*) from conversations")
        print("\nconversations:", cur.fetchone()[0])
    con.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
