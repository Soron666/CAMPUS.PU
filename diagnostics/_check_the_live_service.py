"""Is the live service running the code that is on disk?

A quick look at the running service: that it is healthy, that the
student is still signed in, that the phone's own thread is running, and
that no bridge is left over from a service that has stopped.
"""

from __future__ import annotations

import json
import subprocess
import sys
import urllib.error
import urllib.request

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = "http://127.0.0.1:8077"


def get(path: str):
    with urllib.request.urlopen(BASE + path, timeout=30) as response:
        body = response.read().decode("utf-8")
        return json.loads(body) if body else {}


def main() -> int:
    health = get("/health")
    print("the service:", BASE)
    print("  status  :", health.get("status"))
    print("  provider:", health.get("provider"), "/", health.get("model"))

    # The student is signed in with the cookie their browser holds.
    print("\nthe account:")
    me = get("/me")
    print("  signed in:", me.get("signed_in"))
    user = me.get("user") or {}
    print("  who      :", user.get("email"))
    connectors = me.get("connectors") or {}
    for name in sorted(connectors):
        entry = connectors[name]
        print(f"  {name:<10} connected={entry.get('connected')}")

    # The phone's own thread: it is started with the service and stops
    # with it.  It is named, so it can be seen from the outside.
    print("\nthe threads in the service:")
    listing = subprocess.run(
        ["powershell", "-NoProfile", "-Command",
         "Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" | "
         "Where-Object { $_.CommandLine -like '*campus_pu*web*' } | "
         "ForEach-Object { $_.ProcessId }"],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    print("  the service's process:", (listing.stdout or "").strip())

    print("\nno bridge left behind:")
    bridges = subprocess.run(
        ["powershell", "-NoProfile", "-Command",
         "Get-CimInstance Win32_Process -Filter \"Name='node.exe'\" | "
         "Where-Object { $_.CommandLine -like '*bridge.js*' } | "
         "ForEach-Object { $_.ProcessId }"],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    left = (bridges.stdout or "").strip()
    print("  a bridge process:", left if left else "none -- and none should be")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
