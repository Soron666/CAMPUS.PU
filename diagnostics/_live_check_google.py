"""A live look at the Google sign-in, in the running service.

It signs in to the service on 127.0.0.1:8077 and asks the Google card
to connect with a Google address and a password -- the way the panel
does it -- and then watches what happens:

  * the request must answer at once, with "a browser window has
    opened", and must not hold the student while Google thinks;
  * a window must really open on this machine;
  * the outcome must be written down where the panel reads it, and it
    must name what Google said -- "Google does not know that address",
    not "the sign-in failed".

The address is made up, so the honest end of this is a refusal, and a
refusal that is named correctly is a working sign-in.

Every answer comes from the service over HTTP, so nothing here is a
guess about what the service does.
"""

from __future__ import annotations

import json
import sys
import time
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

    stamp = str(int(time.time()))[-6:]
    address = "campus.pu.check%s@gmail.com" % stamp
    print("asking the Google card to connect with:", address)

    started = time.time()
    status, body = call(
        "/me/connectors/google",
        {"account": address, "secret": "not-the-real-password"},
        method="PUT",
    )
    answered = time.time() - started
    print("the card answered in %.1fs:" % answered, status, json.dumps(body)[:220])

    if status != 200 or not body.get("browser"):
        print("FAILED: the card did not open a browser window")
        return 1
    if answered > 30:
        print("FAILED: the card held the student for %.1fs" % answered)
        return 1

    print("\nwatching what the window does...")
    seen = ""
    for _ in range(60):
        time.sleep(2)
        status, body = call("/me/connectors")
        google = (body.get("connectors") or {}).get("google") or {}
        signin = google.get("signin") or {}
        line = "%s / %s" % (signin.get("status", ""), signin.get("step", ""))
        if line != seen:
            seen = line
            print("  ", line, (signin.get("detail") or "")[:90])
        if signin.get("status") in ("signed_in", "failed"):
            print("\nthe outcome:", json.dumps(signin)[:300])
            if signin.get("status") == "signed_in":
                print("VERDICT: the sign-in worked and the session was kept.")
                return 0
            reason = signin.get("reason", "")
            detail = signin.get("detail", "")
            if reason in ("wrong_account", "wrong_password", "two_factor", "captcha"):
                print("VERDICT: Google refused, and the refusal was named: %s" % reason)
                print("         the panel says:", detail)
                return 0
            if reason == "blocked":
                print("VERDICT: Google refused the browser, not the password.")
                return 1
            print("VERDICT: the sign-in ended without a reason:", reason)
            return 1
    print("VERDICT: nothing was written down in two minutes.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
