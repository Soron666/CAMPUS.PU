import json, pathlib, sys, urllib.request
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
sys.path.insert(0, str(INSTALL))
from campus_pu.accounts import AccountStore
from campus_pu.config import Settings
settings = Settings.from_env()
store = AccountStore(pathlib.Path(settings.accounts_db), master_key=pathlib.Path(settings.accounts_key))
user = store.get_user_by_email("241337037@student.presidency.edu.bd")
cookie = store.start_session(user)
for question in ("CSE403 marks", "my marks 403"):
    body = json.dumps({"question": question}).encode("utf-8")
    request = urllib.request.Request("http://127.0.0.1:8077/chat", data=body, method="POST",
        headers={"Content-Type": "application/json", "Cookie": f"campus_pu_session={cookie}"})
    event = ""
    print("=" * 70); print("Q:", question)
    with urllib.request.urlopen(request, timeout=600) as response:
        for raw in response:
            line = raw.decode("utf-8", "replace").rstrip("\n")
            if line.startswith("event: "):
                event = line[7:]; continue
            if not line.startswith("data: "):
                continue
            try:
                payload = json.loads(line[6:])
            except Exception:
                continue
            if event == "meta":
                print("  meta:", {k: payload.get(k) for k in ("confidence", "personal", "refused", "context_used")})
                print("  sources:", len(payload.get("sources") or []))
            if event == "done":
                answer = payload.get("answer") or {}
                print("  retrieval:", json.dumps(answer.get("retrieval") or {})[:400])
                print("  text:", str(answer.get("answer") or answer.get("text") or "")[:300])
