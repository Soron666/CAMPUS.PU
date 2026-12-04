import json, pathlib, sys
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
sys.path.insert(0, str(INSTALL))
from campus_pu.accounts import AccountStore
from campus_pu.config import Settings
settings = Settings.from_env()
store = AccountStore(pathlib.Path(settings.accounts_db), master_key=pathlib.Path(settings.accounts_key))
user = store.get_user_by_email("241000001@student.presidency.edu.bd")
record = store.get_record(user, "whatsapp") or {}
print("keys:", sorted(record.keys()))
print("--- media:")
for item in (record.get("media") or [])[:6]:
    print(json.dumps(item, ensure_ascii=False)[:300])
print("--- class links:")
for item in (record.get("class_links") or [])[:6]:
    print(json.dumps(item, ensure_ascii=False)[:300])
print("--- a message:")
for item in (record.get("messages") or [])[:3]:
    print(json.dumps(item, ensure_ascii=False)[:300])
