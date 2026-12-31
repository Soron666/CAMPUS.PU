"""Test if conversations are persisted server-side."""
import urllib.request, json, http.cookiejar, time

BASE = "http://127.0.0.1:18136"
jar = http.cookiejar.CookieJar()
opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))

# Sign up
email = f"conv-test-{int(time.time())}@pu.edu.bd"
req = urllib.request.Request(BASE + "/signup", data=json.dumps({"name":"Conv Test","email":email,"password":"hunter2hunter2"}).encode(), headers={"Content-Type":"application/json"})
opener.open(req, timeout=30)

# Ask a question
req = urllib.request.Request(BASE + "/chat", data=json.dumps({"question":"What is the tuition fee?","session_id":"conv-test-123"}).encode(), headers={"Content-Type":"application/json"})
resp = opener.open(req, timeout=120)
raw = resp.read().decode()
print("chat status:", resp.status)
print("chat response (first 300):", raw[:300])

# Check conversations
req = urllib.request.Request(BASE + "/chat/conversations")
resp = opener.open(req, timeout=30)
data = json.loads(resp.read().decode())
print("conversations:", json.dumps(data)[:300])
