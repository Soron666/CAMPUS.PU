"""A quick look at the conversation titles, for debugging."""

import sqlite3
import sys

db = sys.argv[1] if len(sys.argv) > 1 else "data/accounts.db"
con = sqlite3.connect(db)
cur = con.cursor()
cur.execute(
    "SELECT session_id, title, updated_at, length(payload) FROM conversations"
    " ORDER BY updated_at DESC LIMIT 15"
)
for row in cur.fetchall():
    print(row[3], "|", row[2], "|", row[1][:60], "|", row[0][:24])
con.close()
