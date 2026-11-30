"""A live look at the one-stop commands.

It signs in to the running service and asks for the two new commands
the way the page asks for them -- through ``/api/commands/run`` -- and
prints what comes back.  A command that reads the student's record is
only as good as the record it was given, so the answer is read here
rather than assumed.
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


def main() -> int:
    status, body = call("/login", {"email": EMAIL, "password": PASSWORD})
    print("signed in:", status)
    if status != 200:
        print(body)
        return 1

    status, catalogue = call("/api/commands")
    names = [item["name"] for item in catalogue.get("commands", [])]
    print("the commands the page offers:", ", ".join(names))
    for wanted in ("today", "plan"):
        print("  %-6s offered: %s" % (wanted, wanted in names))

    for wanted in ("today", "plan"):
        print("\n" + "=" * 72)
        status, body = call(
            "/api/commands/run", {"command": wanted, "text": wanted}, method="POST"
        )
        print("the command:", wanted, "| status", status)
        if status != 200:
            print(body)
            continue
        print("title:", body.get("title"))
        print("source:", body.get("source"))
        print("-" * 72)
        print(body.get("text", "")[:1400])

    # The chips the page shows.
    status, chips = call("/api/suggestions")
    print("\n" + "=" * 72)
    print("the chips:", status)
    for chip in chips.get("chips", [])[:10]:
        print("  -", chip.get("label", ""), "|", chip.get("sub", ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
