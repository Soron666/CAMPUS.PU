import json, urllib.request, http.cookiejar
BASE = "http://127.0.0.1:18136"
jar = http.cookiejar.CookieJar()
opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
req = urllib.request.Request(
    BASE + "/chat",
    data=json.dumps({"question": "What is the tuition fee for the BSc in CSE programme?", "session_id": "shape-probe"}).encode("utf-8"),
    headers={"Content-Type": "application/json"},
)
with opener.open(req, timeout=300) as response:
    raw = response.read().decode("utf-8")
for block in raw.split("\n\n"):
    name, data = None, []
    for line in block.splitlines():
        if line.startswith("event:"):
            name = line[6:].strip()
        elif line.startswith("data:"):
            data.append(line[5:].strip())
    if name == "meta" and data:
        meta = json.loads("\n".join(data))
        print(json.dumps(meta.get("sources", [])[:2], indent=2))
        break
