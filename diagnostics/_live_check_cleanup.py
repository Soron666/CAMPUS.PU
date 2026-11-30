"""Wipe the throwaway account the checks made.

The live checks signed up a test account on the running service, and
that account now holds a name, some reminders and a couple of
conversations.  None of it is the student's, and none of it should be
left behind on their machine.

The account's own endpoints are used to clear it -- the same paths the
student would use to clear their own -- so nothing is deleted behind
the service's back.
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

print("profile :", call("/api/profile", method="DELETE")[0])
print("reminders:", call("/api/reminders", method="DELETE")[0])
print("chats   :", call("/api/chats", method="DELETE")[0])
print("logout  :", call("/logout", method="POST")[0])

status, data = call("/api/profile")
print("left behind:", data)
