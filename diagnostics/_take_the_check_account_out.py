"""Take the bundle check's throwaway account out of the student's accounts.

The bundle check used to make its account in the copy it unpacked, and
that copy was thrown away afterwards.  The accounts now live in one place
on the machine, so the check made its account in the student's own
place -- "Bundle Check" (bundle-check@pu.edu.bd) sat next to the real
student, and the second run of the check could not make its account
again.

The check now gets a place of its own (see
``_patch_the_bundle_check_reads_the_doctor.py``).  This removes the one
that got in earlier, and nothing else: the student's own account, its
connections, its conversations and its records are not touched.

The database is copied first, so nothing is lost if this goes wrong.
"""

from __future__ import annotations

import pathlib
import shutil
import sqlite3
import sys
import tempfile

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

SHARED = pathlib.Path(r"C:\Users\Rasel-HR\AppData\Local\CAMPUS.PU")
DB = SHARED / "accounts.db"

#: The account the bundle check made for itself.
JUNK_EMAIL = "bundle-check@pu.edu.bd"


def main() -> int:
    if not DB.exists():
        print("no accounts db at", DB)
        return 0

    backup = pathlib.Path(tempfile.mkdtemp(prefix="campus-pu-accounts-backup-"))
    copy = backup / "accounts.db"
    shutil.copy2(DB, copy)
    print("the database is copied to:", copy)

    con = sqlite3.connect(str(DB))
    con.row_factory = sqlite3.Row
    cur = con.cursor()

    cur.execute("select id, email, name from users")
    users = cur.fetchall()
    print("\nbefore:")
    for row in users:
        print(f"  #{row['id']}  {row['email']}  {row['name']}")

    cur.execute("select id from users where email = ?", (JUNK_EMAIL,))
    found = cur.fetchall()
    if not found:
        print("\nthe throwaway account is not there -- nothing to remove")
        con.close()
        return 0

    user_id = found[0]["id"]
    for table in ("conversations", "records", "sessions", "connectors"):
        try:
            cur.execute(f"delete from {table} where user_id = ?", (user_id,))
            print(f"  removed {cur.rowcount} rows from {table}")
        except sqlite3.Error as error:
            print(f"  {table}: {error}")
    cur.execute("delete from users where id = ?", (user_id,))
    print(f"  removed {cur.rowcount} rows from users")
    con.commit()

    cur.execute("select id, email, name from users")
    print("\nafter:")
    for row in cur.fetchall():
        print(f"  #{row['id']}  {row['email']}  {row['name']}")
    con.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
