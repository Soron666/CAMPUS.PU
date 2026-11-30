"""Read the student's own record out of the live install's database."""

from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

DB = Path(
    r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU\data\accounts.db"
)


def main() -> int:
    connection = sqlite3.connect(str(DB))
    cursor = connection.cursor()
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
    print("tables:", [row[0] for row in cursor.fetchall()])
    try:
        cursor.execute(
            "SELECT user_id, key, payload, fetched_at FROM records "
            "ORDER BY fetched_at DESC LIMIT 4"
        )
        for row in cursor.fetchall():
            print("---", row[0], row[1], row[3])
            print(str(row[2])[:1200])
    except Exception as error:  # noqa: BLE001
        print("ERR", error)

    cursor.execute("SELECT payload FROM records WHERE key='sims'")
    row = cursor.fetchone()
    if not row:
        print("no sims record")
        return 0
    payload = json.loads(row[0])
    print("sims keys:", list(payload.keys()))
    groups = payload.get("groups") or {}
    print("sections:", list(groups.keys())[:12])
    for fact in payload.get("facts") or []:
        if fact.get("section") in ("courses", "schedule"):
            print(fact.get("section"), "|", fact.get("label"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
