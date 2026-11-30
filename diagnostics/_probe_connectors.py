"""What the live install already has connected.

The Google connector stores a client id, a client secret and the OAuth
tokens.  The secret and the tokens are never printed: only the names of
the keys are shown, so that it is clear what is there without showing
anything that should not leave the machine.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

ROOT = Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
DB = ROOT / "data" / "accounts.db"

con = sqlite3.connect(str(DB))
con.row_factory = sqlite3.Row
print("tables:", [r["name"] for r in con.execute("select name from sqlite_master where type='table'")])
for r in con.execute("select * from connectors"):
    row = dict(r)
    extra = row.get("extra") or ""
    keys = []
    if extra:
        try:
            keys = sorted(json.loads(extra).keys())
        except Exception:
            keys = ["<not json>"]
    print(
        "connector:",
        row.get("name"),
        "| account:",
        row.get("account"),
        "| secret stored:",
        bool(row.get("secret")),
        "| extra keys:",
        keys,
    )
con.close()
