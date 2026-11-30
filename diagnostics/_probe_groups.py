"""What the WhatsApp record actually holds: the group ids and their names."""
import json, pathlib, sqlite3
db = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU\data\accounts.db")
con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
con.row_factory = sqlite3.Row
for row in con.execute("SELECT user_id, key, payload FROM records WHERE key LIKE '%whatsapp%'"):
    payload = json.loads(row["payload"])
    groups = payload.get("group_list") or []
    messages = payload.get("messages") or []
    print("user", row["user_id"], "groups:", len(groups), "messages:", len(messages))
    for group in groups[:6]:
        print("   group:", json.dumps(group, ensure_ascii=False))
    seen = set()
    for message in messages:
        g = str(message.get("group") or "")
        if g and g not in seen:
            seen.add(g)
            print("   message group:", g, "| from:", str(message.get("from") or "")[:30],
                  "| keys:", sorted(message.keys()))
    print()
