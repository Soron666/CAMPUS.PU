"""What does the panel see when it asks for the connectors?

The live check watches the sign-in through this endpoint, so the
endpoint itself is worth a look: the status code, the Google entry,
and the sign-in record inside it.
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
            return response.status, response.read().decode("utf-8")
    except urllib.error.HTTPError as error:
        return error.code, error.read().decode("utf-8")
    except Exception as error:  # noqa: BLE001
        return "ERR", str(error)


def main() -> int:
    status, body = call("/login", {"email": EMAIL, "password": PASSWORD})
    print("login:", status, body[:120])
    status, body = call("/me/connectors")
    print("\nconnectors:", status)
    try:
        parsed = json.loads(body)
        google = (parsed.get("connectors") or {}).get("google") or {}
        print("the google entry:", json.dumps(google, indent=2)[:700])
    except Exception as error:  # noqa: BLE001
        print("the body was not json:", error)
        print(body[:600])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
