"""Does the Google connector still work with only the student's address?

Three things are checked against the live service:

1. the connector's status says whether the Cloud credentials are in place;
2. ``/me/google/authorise`` puts the student's own address into Google's
   sign-in box, so the only thing they have to type there is their
   password;
3. saving the connector again **without** the client id keeps the one
   that is already there -- the student is not asked for it twice.

Nothing is printed except the shape of the answer: the client id, the
secret and the token are never shown.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from urllib.parse import parse_qs, urlparse

BASE = "http://127.0.0.1:8077"
COOKIE = "campus_pu_session=FrBUNQEy2R4eklKkIu82eMCdO4_bjmKMHOdS20FDhIk"


def call(method: str, path: str, payload: dict | None = None) -> dict:
    body = json.dumps(payload).encode() if payload is not None else None
    request = urllib.request.Request(
        BASE + path,
        data=body,
        method=method,
        headers={
            "Content-Type": "application/json",
            "Cookie": COOKIE,
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        return {"__status__": error.code, "__body__": error.read().decode("utf-8")[:400]}


status = call("GET", "/me/connectors")
google = (status.get("connectors") or {}).get("google") or {}
print("google connector:")
print("  connected   :", google.get("connected"))
print("  has_client  :", google.get("has_client"))
print("  signed_in   :", google.get("signed_in"))
print("  account set :", bool(google.get("account")))

authorise = call("GET", "/me/google/authorise?account=student@example.com")
url = authorise.get("url", "")
query = parse_qs(urlparse(url).query) if url else {}
print("\nauthorise:")
print("  status      :", authorise.get("__status__", 200))
print("  host        :", urlparse(url).netloc)
print("  scopes      :", len(authorise.get("scopes") or []))
print("  login_hint  :", (query.get("login_hint") or ["<none>"])[0])
print("  redirect    :", (query.get("redirect_uri") or ["<none>"])[0])

saved = call("PUT", "/me/connectors/google", {"account": ""})
after = (call("GET", "/me/connectors").get("connectors") or {}).get("google") or {}
print("\nsaving again without the client id:")
print("  status      :", saved.get("__status__", 200))
print("  has_client  :", after.get("has_client"), "(kept)")
print("  connected   :", after.get("connected"))
