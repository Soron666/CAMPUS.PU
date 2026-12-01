"""Bring every copy's accounts into the shared place, once.

The student has a lot of copies of CAMPUS.PU, and some of them hold
connections the others do not.  The shared place is where they belong
now, so this brings them all there -- the newest of each service wins
-- and leaves every old file where it is.
"""

from __future__ import annotations

import pathlib
import sqlite3
import sys

ROOT = pathlib.Path(r"C:\Users\Rasel-HR\.minimax-agent\projects\campus-pu")
DESKTOP = pathlib.Path(r"C:\Users\Rasel-HR\Desktop")
sys.path.insert(0, str(ROOT))

from campus_pu.accounts import AccountStore, migrate_accounts  # noqa: E402
from campus_pu.config import Settings  # noqa: E402
from campus_pu.llm_settings import migrate_saved_key  # noqa: E402


def main() -> int:
    settings = Settings.from_env()
    shared = AccountStore(
        pathlib.Path(settings.accounts_db),
        master_key=pathlib.Path(settings.accounts_key),
    )
    print("the shared place:", settings.accounts_db)
    print()
    for database in sorted(DESKTOP.glob("**/data/accounts.db")):
        copy = database.parent.parent
        try:
            connection = sqlite3.connect(f"file:{database}?mode=ro", uri=True)
            connection.row_factory = sqlite3.Row
            users = connection.execute("SELECT email FROM users").fetchall()
            names = connection.execute("SELECT name FROM connectors").fetchall()
            connection.close()
        except Exception as error:  # noqa: BLE001
            print(f"{copy.name:42} unreadable: {error}")
            continue
        if not users:
            continue
        moved = migrate_accounts(
            shared, database, database.parent / "master.key"
        )
        key_moved = migrate_saved_key(
            settings,
            database.parent / "llm.json",
            database.parent / "master.key",
        )
        print(
            f"{copy.name:42} "
            f"users={[row['email'] for row in users]} "
            f"connectors={[row['name'] for row in names]} -> moved {moved}"
            + (" (the key too)" if key_moved else "")
        )
    print()
    for user in shared.list_users():
        print(user.email, "->", shared.connector_names(user))
    shared.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
