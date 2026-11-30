"""A live look at PUPA's memory of the student, and what she does about it.

It signs up a throwaway account on the running service and then asks the
service the things a student would ask:

  * does she keep a fact about the student;
  * does she set a reminder, and say when it is;
  * does she triage what matters, and say why;
  * does she do something surprising, and is it a true thing;
  * does the panel hold all of it at once.

Every answer comes from the service over HTTP, so nothing here is a
guess about what the service does.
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


print("== sign in ==")
status, data = call(
    "/login", {"email": EMAIL, "password": PASSWORD}
)
if status != 200:
    status, data = call(
        "/signup", {"name": "Live Check", "email": EMAIL, "password": PASSWORD}
    )
print(status, str(data)[:120])

print("\n== she keeps what she is told about the student ==")
status, data = call("/api/profile", {"fact": "remember my name is Rasel"})
print("teach:", status, str(data.get("key", "")), str(data.get("value", "")))
status, data = call("/api/profile")
print("read back:", status, str(data.get("description", ""))[:160])

print("\n== a reminder ==")
status, data = call(
    "/api/reminders",
    {"text": "submit the ENG 105 assignment", "when": "tomorrow at 11"},
)
print("set:", status, str(data.get("reminder", {}).get("text", "")), str(data.get("reminder", {}).get("at", "")))
status, data = call("/api/reminders")
print("list:", status, len(data.get("reminders", [])), "reminder(s)")

print("\n== a reminder with no time is refused ==")
status, data = call("/api/reminders", {"text": "call home", "when": "soon"})
print(status, str(data.get("detail", ""))[:140])

print("\n== what matters ==")
status, data = call("/api/important")
print(status, str(data.get("items", []))[:220])

print("\n== the surprise ==")
status, data = call("/api/pupa/surprise?fresh=1")
found = data.get("surprise", {}) if isinstance(data, dict) else {}
print(status, "available:", data.get("available"), "|", found.get("kind"), "|", found.get("title"))
print("   why:", found.get("why", "")[:120])
print("   art:", (found.get("art", "") or "")[:60].replace("\n", " / "))
status, data = call("/api/pupa/surprise")
print("   the day's own:", data.get("available"), "|", str(data.get("reason", ""))[:80])

print("\n== the panel ==")
status, data = call("/api/pupa/panel")
print(status, "profile:", len(data.get("profile", [])),
      "| reminders:", len(data.get("reminders", [])),
      "| important:", len(data.get("important", [])),
      "| chats:", len(data.get("chats", [])))
print("   description:", str(data.get("description", ""))[:120])

print("\n== the commands ==")
status, data = call("/api/commands")
names = [command["name"] for command in data.get("commands", [])]
print(status, names)

print("\n== a fact, said as a sentence ==")
status, data = call("/api/commands/run", {"text": "what do you remember about me"})
print(status, str(data.get("text", ""))[:220])
