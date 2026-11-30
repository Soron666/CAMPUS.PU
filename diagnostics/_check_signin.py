"""Can the student sign in, and can they make an account?

Three things are checked: the service says which copy it is, a sign-in
to an address this copy does not know says so in words the student can
act on, and an account can be made.
"""

from __future__ import annotations

import json
import pathlib
import sys
import urllib.error
import urllib.request

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
sys.path.insert(0, str(INSTALL))
BASE = "http://127.0.0.1:8077"


def call(path: str, payload: dict | None = None) -> tuple[int, dict]:
    request = urllib.request.Request(
        BASE + path,
        data=json.dumps(payload).encode("utf-8") if payload is not None else None,
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return response.status, json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        return error.code, json.loads(error.read().decode("utf-8"))
    except Exception as error:  # noqa: BLE001 - reported, not raised
        return 0, {"error": str(error)}


def main() -> int:
    from campus_pu.util import ensure_ascii_stream

    ensure_ascii_stream()
    print("-- which copy is this?")
    status, api = call("/api")
    print("   ", api.get("where"))
    if not api.get("where", {}).get("root"):
        print("   FAILED: the service does not say where it lives")
        return 1

    print("\n-- a sign-in to an address this copy does not know")
    status, body = call("/login", {
        "email": "nobody@student.presidency.edu.bd",
        "password": "whatever123",
    })
    print("   status:", status)
    print("   the message:", body.get("detail"))
    if status != 401 or "different copy" not in str(body.get("detail")):
        print("   FAILED: the message does not tell the student what to do")
        return 1

    print("\n-- an account can be made")
    status, body = call("/signup", {
        "name": "Sign Up Check",
        "email": "signup-check@pu.edu.bd",
        "password": "hunter2hunter2",
    })
    print("   status:", status)
    print("   the account:", (body.get("user") or {}).get("email"))
    if status != 200 or not (body.get("user") or {}).get("email"):
        print("   FAILED:", body)
        return 1

    print("\n-- and the same address cannot be made twice")
    status, body = call("/signup", {
        "name": "Sign Up Check",
        "email": "signup-check@pu.edu.bd",
        "password": "hunter2hunter2",
    })
    print("   status:", status)
    print("   the message:", body.get("detail"))
    if status != 400 or "CAMPUS.PU is:" not in str(body.get("detail")):
        print("   FAILED: the message does not name the copy")
        return 1

    print("\n-- a sign-in that is right works")
    status, body = call("/login", {
        "email": "signup-check@pu.edu.bd",
        "password": "hunter2hunter2",
    })
    print("   status:", status, "| the account:", (body.get("user") or {}).get("email"))
    if status != 200:
        print("   FAILED:", body)
        return 1

    print("\nAll three work.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
