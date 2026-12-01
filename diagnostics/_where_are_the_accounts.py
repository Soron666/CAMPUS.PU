"""Where does each copy of CAMPUS.PU keep its accounts?

The student has a lot of copies on the Desktop, and a connection is
kept in the accounts database of the copy it was made in.  So this
looks at every copy and says which accounts and which connections it
holds -- no secrets, only the names and the connector names.
"""

from __future__ import annotations

import pathlib
import sqlite3
import sys

DESKTOP = pathlib.Path(r"C:\Users\Rasel-HR\Desktop")
sys.stdout.reconfigure(encoding="utf-8")


def main() -> int:
    rows = []
    for database in sorted(DESKTOP.glob("**/data/accounts.db")):
        copy = database.parent.parent.name
        try:
            connection = sqlite3.connect(f"file:{database}?mode=ro", uri=True)
            connection.row_factory = sqlite3.Row
            users = connection.execute("SELECT id, email FROM users").fetchall()
            names = []
            for user in users:
                connectors = connection.execute(
                    "SELECT name FROM connectors WHERE user_id = ?", (user["id"],)
                ).fetchall()
                names.append(
                    f"{user['email']}[{','.join(c['name'] for c in connectors) or 'none'}]"
                )
            connection.close()
        except Exception as error:  # noqa: BLE001 - a copy that cannot be read is said so
            rows.append(f"{copy:44} unreadable: {error}")
            continue
        if names:
            rows.append(f"{copy:44} {'  '.join(names)}")
        else:
            rows.append(f"{copy:44} (no accounts)")
    print("\n".join(rows))
    print()
    print("the copies found:", len(rows))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
