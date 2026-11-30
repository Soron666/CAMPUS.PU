"""Does PUPA say the same thing twice?

The announcements are polled every two minutes, so anything said must be
said **once**.  The counts that say what has grown are kept with the
account, and the second poll must find nothing new to say.

This is the check that the missing ``import time`` used to fail: the
counts were written inside a ``try`` that swallowed every exception, so
the name was never stored, so every poll announced the same thing again
for ever.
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


call("/login", {"email": EMAIL, "password": PASSWORD})

print("== the announcements, twice ==")
status, first = call("/api/pupa/announcements")
print("first :", status, [item["title"] for item in first.get("announcements", [])])
print("   summary:", str(first.get("summary", ""))[:140])
status, second = call("/api/pupa/announcements")
print("second:", status, [item["title"] for item in second.get("announcements", [])])

print("\n== the chips are the student's own ==")
status, data = call("/api/suggestions")
titles = [chip["title"] for chip in data.get("chips", [])]
print(status, titles)
