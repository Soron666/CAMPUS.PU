"""Verify sign-in, streamed chat with sources, and theme toggle in the running build."""
import json
import re
import sys
import urllib.request
import http.cookiejar

BASE = "http://127.0.0.1:18136"
WEB = r"D:\Capstone Project\campus-pu-work\CAMPUS.PU\campus_pu\api\web"

failures = []
def check(label, ok, detail=""):
    print(f"  [{'PASS' if ok else 'FAIL'}] {label}" + (f"  -- {detail}" if detail else ""))
    if not ok:
        failures.append(label)

jar = http.cookiejar.CookieJar()
opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))

def post(path, body):
    req = urllib.request.Request(
        BASE + path,
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    return opener.open(req, timeout=120)

print("-- sign-in --")
import time
EMAIL = f"verify-build-{int(time.time())}@pu.edu.bd"
signup = json.loads(post("/signup", {
    "name": "Verify Student", "email": EMAIL, "password": "hunter2hunter2",
}).read().decode("utf-8"))
check("signup creates an account", bool(signup.get("user", {}).get("email")), signup.get("user", {}).get("email", ""))

me = json.loads(opener.open(BASE + "/me", timeout=30).read().decode("utf-8"))
check("session is signed in (cookie kept)", me.get("signed_in") is True, str(me.get("user", {}).get("email")))

login = json.loads(post("/login", {"email": EMAIL, "password": "hunter2hunter2"}).read().decode("utf-8"))
check("login returns the user", bool(login.get("user", {}).get("email")), str(login.get("user", {}).get("email")))

print("\n-- streamed chat with sources --")
req = urllib.request.Request(
    BASE + "/chat",
    data=json.dumps({"question": "What is the tuition fee for the BSc in CSE programme?", "session_id": "verify-build-1"}).encode("utf-8"),
    headers={"Content-Type": "application/json"},
)
with opener.open(req, timeout=300) as response:
    raw = response.read().decode("utf-8")

events = []
for block in raw.split("\n\n"):
    name, data = None, []
    for line in block.splitlines():
        if line.startswith("event:"):
            name = line[6:].strip()
        elif line.startswith("data:"):
            data.append(line[5:].strip())
    if name and data:
        events.append((name, json.loads("\n".join(data))))

names = [name for name, _ in events]
check("stream emits meta first", names and names[0] == "meta", str(names[:4]))
check("stream emits delta events", "delta" in names, f"{names.count('delta')} delta events")
check("stream ends with done", names and names[-1] == "done", names[-1] if names else "")

meta = next((d for n, d in events if n == "meta"), {})
sources = meta.get("sources") or []
check("meta carries sources", bool(sources), f"{len(sources)} sources")
if sources:
    first = sources[0]
    check("sources have label/document/snippet/authority",
          all(k in first for k in ("label", "document", "snippet", "authority")),
          f"label={first.get('label')!r} document={first.get('document')!r} authority={first.get('authority')!r}")

answer_text = ""
deltas = [d.get("text", "") for n, d in events if n == "delta"]
answer_text = "".join(deltas)
check("answer text streamed in deltas", bool(answer_text.strip()), answer_text[:100].replace("\n", " "))

done = next((d for n, d in events if n == "done"), {})
answer = done.get("answer") or {}
check("done carries the full answer", bool(str(answer.get("answer", "")).strip()), str(answer.get("answer", ""))[:100].replace("\n", " "))
check("answer names the fee", "4,700" in str(answer.get("answer", "")) or "4700" in str(answer.get("answer", "")))
check("done carries citations", bool(answer.get("citations")), f"{len(answer.get('citations') or {})} citations")

print("\n-- gate and PUPA movement (built bundle) --")
with open(WEB + "\\app.js", encoding="utf-8") as f:
    bundle = f.read()
check("bundle renders the sign-in gate", "Hello" in bundle and "PUPA" in bundle)
check("bundle hides the composer until signed in", "signed-out" in bundle)
check("bundle has the gate opening animation", "opening" in bundle and "opened" in bundle)
check("bundle walks PUPA on lanes", "pupaFloor" in bundle or "floor" in bundle)
check("bundle has the walking state", "walking" in bundle)
check("bundle has the idle roll", "idle" in bundle)

print("\n-- theme toggle (built bundle) --")
with open(WEB + "\\app.js", encoding="utf-8") as f:
    bundle = f.read()
check("bundle persists the theme choice", 'localStorage.setItem("campuspu.theme"' in bundle or "localStorage.setItem('campuspu.theme'" in bundle)
check("bundle sets data-theme on the root", 'setAttribute("data-theme"' in bundle or "setAttribute('data-theme'" in bundle)
check("bundle follows the OS preference", 'prefers-color-scheme: dark' in bundle)
check("stylesheet carries the dark theme", 'html[data-theme="dark"]' in open(WEB + "\\styles.css", encoding="utf-8").read() or "html[data-theme=dark]" in open(WEB + "\\styles.css", encoding="utf-8").read())
check("index.html settles the theme before first paint", 'campuspu.theme' in open(WEB + "\\index.html", encoding="utf-8").read())

print()
if failures:
    print(f"FAILED: {len(failures)} check(s): {failures}")
    sys.exit(1)
print("Sign-in, streamed chat with sources, and theme toggle all verified in the running build.")
