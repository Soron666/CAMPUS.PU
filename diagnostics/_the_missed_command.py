import json, pathlib, sys, urllib.request
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
sys.path.insert(0, str(INSTALL))
from campus_pu.accounts import AccountStore
from campus_pu.config import Settings
settings = Settings.from_env()
store = AccountStore(pathlib.Path(settings.accounts_db), master_key=pathlib.Path(settings.accounts_key))
user = store.get_user_by_email("241000001@student.presidency.edu.bd")
cookie = store.start_session(user)
for text in ("What you have missed", "What have I missed?"):
    body = json.dumps({"text": text}).encode("utf-8")
    request = urllib.request.Request("http://127.0.0.1:8077/api/commands/run", data=body, method="POST",
        headers={"Content-Type": "application/json", "Cookie": f"campus_pu_session={cookie}"})
    with urllib.request.urlopen(request, timeout=600) as response:
        payload = json.loads(response.read().decode("utf-8", "replace"))
    print("=" * 74)
    print("Q:", text, "| matched:", payload.get("matched"), "| name:", payload.get("name"))
    print(payload.get("text") or payload.get("answer") or payload)
