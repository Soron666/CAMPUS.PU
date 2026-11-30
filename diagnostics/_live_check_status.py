"""A live look at the connector panel and the help overview.

The Google card must say how it is connected (password, or OAuth, or not at
all) without ever showing a client secret, and the help overview must list
the commands a signed-out visitor can run.
"""

from __future__ import annotations

import json
import sys
import urllib.error
import urllib.request

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8077"
EMAIL = "campus.pu.check@gmail.com"
PASSWORD = "campus-pu-check-hunter2"

opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor())


def call(path: str, body=None, method: str | None = None):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    request = urllib.request.Request(
        BASE + path, data=data, headers={"Content-Type": "application/json"}, method=method
    )
    try:
        with opener.open(request, timeout=60) as response:
            return response.status, json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        try:
            return error.code, json.loads(error.read().decode("utf-8"))
        except Exception:  # noqa: BLE001
            return error.code, {}
    except Exception as error:  # noqa: BLE001
        return "ERR", {"error": str(error)}


call("/signup", {"name": "Live Check", "email": EMAIL, "password": PASSWORD})
status, data = call("/login", {"email": EMAIL, "password": PASSWORD})
print("login:", status)

print("\n== the connector panel ==")
status, data = call("/me/connectors")
google = None
for entry in data.get("connectors", []):
    if entry.get("name") == "google":
        google = entry
print(status, json.dumps(google, indent=2)[:900])
if google is not None:
    blob = json.dumps(google)
    print("   a secret is shown:", "client_secret" in blob or "AQ." in blob)

print("\n== the help overview ==")
status, data = call("/api/commands/run", {"text": "help"})
print(status)
print(data.get("output", data.get("result", ""))[:1600])
