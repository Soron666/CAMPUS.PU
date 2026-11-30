"""What the service actually has for WhatsApp.

The pipeline for reading WhatsApp exists, but a pipeline is not data.
This reads the live install's own account database and says what is
really there:

  * which accounts exist;
  * which connectors are attached to them;
  * and whether the WhatsApp record holds any groups or messages.

Nothing is written and no secret is printed: the connectors are listed
by name, and the WhatsApp record is summarised by counts.
"""

from __future__ import annotations

import json
import pathlib
import sqlite3
import sys

DATA = pathlib.Path(
    r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU\data\accounts.db"
)


def main() -> int:
    if not DATA.exists():
        print("there is no account database at:", DATA)
        return 1
    connection = sqlite3.connect(f"file:{DATA}?mode=ro", uri=True)
    connection.row_factory = sqlite3.Row

    users = connection.execute(
        "SELECT id, name, email FROM users ORDER BY id"
    ).fetchall()
    print("accounts:", len(users))
    for user in users:
        print(f"  {user['id']}: {user['name']} <{user['email']}>")

    print()
    print("connectors:")
    rows = connection.execute(
        "SELECT user_id, name, account, connected_at FROM connectors ORDER BY user_id, name"
    ).fetchall()
    if not rows:
        print("  none")
    for row in rows:
        print(
            f"  user {row['user_id']}: {row['name']}"
            f" ({row['account'] or 'no account'}) since {row['connected_at']}"
        )

    print()
    print("the WhatsApp record:")
    rows = connection.execute(
        "SELECT user_id, key, payload, fetched_at FROM records"
        " WHERE key LIKE '%whatsapp%'"
    ).fetchall()
    if not rows:
        print("  no WhatsApp record has ever been written")
    for row in rows:
        try:
            payload = json.loads(row["payload"])
        except ValueError:
            payload = {}
        groups = payload.get("group_list") or []
        messages = payload.get("messages") or []
        print(f"  user {row['user_id']}: {len(groups)} groups, {len(messages)} messages")
        print(f"    written at {row['fetched_at']}")
        for message in messages[-3:]:
            print(
                "    -", str(message.get("group") or "")[:40],
                "|", str(message.get("text") or message.get("body") or "")[:60],
            )

    print()
    print("every record, by key:")
    rows = connection.execute(
        "SELECT user_id, key, fetched_at FROM records ORDER BY user_id, key"
    ).fetchall()
    for row in rows:
        print(f"  user {row['user_id']}: {row['key']} (at {row['fetched_at']})")

    connection.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
