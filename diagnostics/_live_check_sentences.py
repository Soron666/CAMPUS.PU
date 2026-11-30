"""What a student actually types, on the running service.

The sentences are the feature: "remember my name is Rasel", "remind me
to submit the assignment at 5pm", "surprise me", "forget my name".  They
are asked over HTTP against the live service, and the answer and the
state afterwards are both printed, so nothing here is a claim.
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
        with opener.open(request, timeout=90) as response:
            return response.status, json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        try:
            return error.code, json.loads(error.read().decode("utf-8"))
        except Exception:  # noqa: BLE001
            return error.code, {}
    except Exception as error:  # noqa: BLE001
        return "ERR", {"error": str(error)}


def chat(question: str) -> str:
    """Ask one question and return the answer."""

    request = urllib.request.Request(
        BASE + "/chat",
        data=json.dumps({"question": question, "session_id": "live-check"}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    text = ""
    event = ""
    with opener.open(request, timeout=120) as response:
        for raw in response:
            line = raw.decode("utf-8").strip()
            if line.startswith("event: "):
                event = line[7:]
            elif line.startswith("data: ") and event == "done":
                text = json.loads(line[6:])["answer"].get("answer", "")
    return text


call("/login", {"email": EMAIL, "password": PASSWORD})

print("== 'remember my name is Rasel' ==")
print(" ", chat("remember my name is Rasel"))

print("\n== 'remind me to submit the ENG 105 assignment at 5pm' ==")
print(" ", chat("remind me to submit the ENG 105 assignment at 5pm"))

print("\n== 'remind me to call home' (no time) ==")
print(" ", chat("remind me to call home"))

print("\n== 'surprise me' ==")
print(" ", chat("surprise me")[:220])

print("\n== 'what do you remember about me' ==")
print(" ", chat("what do you remember about me")[:220])

print("\n== 'forget my name' ==")
print(" ", chat("forget my name"))

print("\n== the state afterwards ==")
status, data = call("/api/profile")
print("  profile:", data.get("facts"))
status, data = call("/api/reminders")
print("  reminders:", [(item["text"], item["done"]) for item in data.get("reminders", [])])
