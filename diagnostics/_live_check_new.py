"""A live check of the new connectors and the new memory, end to end.

It signs up a throwaway account on the running service, and then asks
the service the questions a student would ask:

  * does the Google card accept an address and a password, and does it
    report a refusal honestly instead of claiming to be connected?
  * does the talking memory take a phrase, keep it, and read it back?
  * does PUPA say what she has read?
  * do the chips change?

Nothing here is a guess about the service: every answer comes from the
service over HTTP.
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
        with opener.open(request, timeout=120) as response:
            return response.status, json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        try:
            return error.code, json.loads(error.read().decode("utf-8"))
        except Exception:  # noqa: BLE001
            return error.code, {}
    except Exception as error:  # noqa: BLE001
        return "ERR", {"error": str(error)}


print("== sign up ==")
status, data = call(
    "/signup",
    {"name": "Live Check", "email": EMAIL, "password": PASSWORD},
)
if status != 200:
    # The account is already there from an earlier run: sign in instead.
    status, data = call("/login", {"email": EMAIL, "password": PASSWORD})
print(status, str(data)[:120])

print("\n== Google with an address and a password ==")
status, data = call(
    "/me/connectors/google",
    {"account": "nosuchaccount.pu.check@gmail.com", "secret": "not-the-password"},
    method="PUT",
)
print(status, str(data.get("detail") or data)[:300])
print("   (a refusal must be named, and must not be 'connected')")

status, data = call("/me/connectors/google")
print("   status of the connector:", status, str(data)[:220])

print("\n== the talking memory ==")
status, data = call("/api/memory", {"phrase": "hw", "expansion": "homework"})
print("learn:", status, str(data)[:200])
status, data = call("/api/memory")
print("read back:", status, str(data)[:220])

print("\n== what PUPA has read ==")
status, data = call("/api/pupa/announcements")
print(status, str(data)[:300])
status, data = call("/api/pupa/status")
print("status:", status, str(data)[:200])

print("\n== the chips ==")
status, first = call("/api/suggestions")
status2, second = call("/api/suggestions")
titles_one = [chip["title"] for chip in first.get("chips", [])]
titles_two = [chip["title"] for chip in second.get("chips", [])]
print("first :", titles_one)
print("second:", titles_two)
print("   the row is the student's own:", titles_one[:3])

print("\n== a mistyped command ==")
status, data = call("/api/suggest", {"text": "what is my cgp"})
print(status, str(data.get("suggestion"))[:220])
