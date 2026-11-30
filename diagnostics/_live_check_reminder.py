"""A live look at the reminder path and the new commands.

The chat path is asked the things a student says:

  * a reminder with a time -- it is set, and it says when;
  * a reminder with no time and nothing in the record -- it is
    **refused**, and the student is asked when;
  * a lesson -- the service says what was learnt, so that the page can
    draw it.

Everything comes back over HTTP from the running service.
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
            return response.status, response.read().decode("utf-8")
    except urllib.error.HTTPError as error:
        return error.code, error.read().decode("utf-8")
    except Exception as error:  # noqa: BLE001
        return "ERR", str(error)


def chat(line: str):
    status, body = call("/chat", {"question": line})
    answer = ""
    learned = None
    for block in body.split("\n\n"):
        if "event: done" not in block:
            continue
        for row in block.splitlines():
            if row.startswith("data:"):
                try:
                    payload = json.loads(row.split(":", 1)[1].strip())
                except Exception:  # noqa: BLE001
                    continue
                answer = str((payload.get("answer") or {}).get("answer", ""))
                learned = payload.get("learned")
    return status, answer, learned


def main() -> int:
    status, body = call("/login", {"email": EMAIL, "password": PASSWORD})
    print("signed in:", status)
    if status != 200:
        print(body)
        return 1

    failures = []

    status, answer, learned = chat("remind me to call home")
    print("\n-- a reminder with no time --")
    print("  ", answer[:150])
    if "Tell me when" not in answer:
        failures.append("a reminder with no time was not refused")

    status, answer, learned = chat("remind me to submit the ENG 105 assignment at 5pm")
    print("\n-- a reminder with a time --")
    print("  ", answer[:150])
    if "I will remind you" not in answer:
        failures.append("a reminder with a time was not set")

    status, answer, learned = chat("remember that hw2 means homework2")
    print("\n-- a lesson --")
    print("  ", answer[:150])
    print("   what was learnt:", learned)
    if not learned or learned.get("phrase") != "hw2":
        failures.append("the lesson did not say what was learnt")

    print()
    if failures:
        for line in failures:
            print("FAILED:", line)
        return 1
    print("VERDICT: the reminders behave, and the lesson says what it taught.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
