"""Does the alarm actually ring?

A reminder that is due is announced once, and then it is done -- an
alarm that goes off every two minutes is an alarm nobody turns off.

The test writes a reminder whose moment has already passed into the
account's own file, asks the service what PUPA has to say, asks again,
and then asks a third time after the reminder has been taken back.  It
is the only honest way to hear the alarm without waiting for it.
"""

from __future__ import annotations

import hashlib
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8077"
DATA = Path(sys.argv[2]) if len(sys.argv) > 2 else Path(
    r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU\data"
)
EMAIL = "campus.pu.check@gmail.com"
PASSWORD = "campus-pu-check-hunter2"
ACCOUNT_ID = "3"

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

# A reminder whose moment has already passed.
digest = hashlib.sha256(ACCOUNT_ID.encode("utf-8")).hexdigest()[:16]
path = DATA / "reminders" / f"{digest}.json"
path.parent.mkdir(parents=True, exist_ok=True)
reminder = {
    "id": "due-check-01",
    "text": "hand in the ENG 105 assignment",
    "at": time.time() - 30,
    "created": time.time() - 600,
    "done": False,
    "source": "student",
}
path.write_text(
    json.dumps({"reminders": [reminder]}, ensure_ascii=False, indent=2), encoding="utf-8"
)
print("wrote a reminder that is already due:", path.name)

print("\n== the first poll ==")
status, data = call("/api/pupa/announcements")
for item in data.get("announcements", []):
    print("  ", item["kind"], "|", item["title"], "|", str(item["text"])[:110])
kinds = [item["kind"] for item in data.get("announcements", [])]
print("   the alarm rang:", "reminder" in kinds)

print("\n== the second poll ==")
status, data = call("/api/pupa/announcements")
kinds = [item["kind"] for item in data.get("announcements", [])]
print("   the alarm rang again:", "reminder" in kinds, "| said:", kinds)

print("\n== the reminder is done ==")
status, data = call("/api/reminders")
for item in data.get("reminders", []):
    if item["id"] == "due-check-01":
        print("   done:", item["done"])
