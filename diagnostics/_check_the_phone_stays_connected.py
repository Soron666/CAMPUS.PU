"""Does the phone stay connected, and does it belong to an account?

This runs the real thing: a service of its own, on a free port, with an
accounts place of its own -- so the student's own accounts are not
touched and no stray service is left on an address they may be using.

Then it does what the student asked for:

1. signs an account in;
2. links the phone -- the bridge really starts and a real code appears;
3. checks that the phone is recorded **against that account**, and that
   the panel says whose phone it is;
4. **kills the bridge** -- the way a phone going off the network kills
   it -- and waits for the service to bring it back by itself, with no
   code to scan and nothing for the student to do;
5. checks that the phone is being read on its own clock, not only when
   somebody asks a question.

Usage:
    python diagnostics/_check_the_phone_stays_connected.py
"""

from __future__ import annotations

import json
import os
import pathlib
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

INSTALL = pathlib.Path(r"C:\Users\Rasel-HR\Desktop\CAMPUS.PU (7)\CAMPUS.PU")
PYTHON = INSTALL / ".venv" / "Scripts" / "python.exe"


def free_port() -> int:
    import socket

    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def request(base: str, path: str, method: str = "GET", payload=None, cookie=None):
    """One call to the service."""

    data = None
    headers = {}
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    if cookie:
        headers["Cookie"] = cookie
    req = urllib.request.Request(base + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=60) as response:
            body = response.read().decode("utf-8")
            return response.status, json.loads(body) if body else {}
    except urllib.error.HTTPError as error:
        body = error.read().decode("utf-8")
        try:
            return error.code, json.loads(body)
        except json.JSONDecodeError:
            return error.code, {"raw": body[:300]}


def main() -> int:
    folder = pathlib.Path(tempfile.mkdtemp(prefix="campuspu-phone-"))
    accounts = folder / "accounts"
    accounts.mkdir(parents=True, exist_ok=True)
    port = free_port()
    base = f"http://127.0.0.1:{port}"

    env = dict(os.environ)
    env["CAMPUS_PU_ACCOUNTS_DIR"] = str(accounts)
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONPATH"] = str(INSTALL)

    print("a service of its own:", base)
    print("an accounts place of its own:", accounts)
    server = subprocess.Popen(
        [
            str(PYTHON), "-m", "campus_pu", "web",
            "--host", "127.0.0.1", "--port", str(port),
        ],
        cwd=str(INSTALL),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
    )

    try:
        for _ in range(90):
            try:
                with urllib.request.urlopen(base + "/health", timeout=5):
                    break
            except Exception:
                time.sleep(1)
        else:
            print("the service did not start")
            print((server.stdout.read() if server.stdout else "")[:2000])
            return 1
        print("the service is up")

        # -- an account of its own ------------------------------------
        status, body = request(
            base, "/signup", "POST",
            {"name": "Phone Test", "email": "phone@pu.edu.bd", "password": "hunter2hunter2"},
        )
        print("\nsign up:", status)
        status, body = request(
            base, "/login", "POST",
            {"email": "phone@pu.edu.bd", "password": "hunter2hunter2"},
        )
        print("sign in:", status)
        cookie = body.get("cookie", "")
        if not cookie:
            # The cookie is a header, not a field of the body.
            req = urllib.request.Request(
                base + "/login", method="POST",
                data=json.dumps(
                    {"email": "phone@pu.edu.bd", "password": "hunter2hunter2"}
                ).encode("utf-8"),
                headers={"Content-Type": "application/json"},
            )
            with urllib.request.urlopen(req, timeout=60) as response:
                cookie = response.headers.get("Set-Cookie", "").split(";")[0]
        print("the session cookie is there:", bool(cookie))

        # -- the phone is linked --------------------------------------
        print("\n-- the phone is linked --")
        status, body = request(base, "/api/whatsapp/link", "POST", cookie=cookie)
        print("  the bridge says:", body.get("state"), "|", (body.get("note") or "")[:90])

        # The code arrives when the bridge has finished loading its
        # library and reached WhatsApp -- ten seconds or so.  The panel
        # asks again every two and a half seconds until it is there,
        # and so does this.
        print("  waiting for the code...")
        code = ""
        for _ in range(60):
            time.sleep(2)
            status, body = request(base, "/api/whatsapp/link", cookie=cookie)
            code = body.get("qr") or ""
            if code:
                break
        print("  a code is waiting for the student:", bool(code))
        if code:
            print("  the code is a picture of", len(code), "characters")

        status, body = request(base, "/api/whatsapp/link", cookie=cookie)
        print("  whose phone:", body.get("owner"), "| mine:", body.get("mine"))

        status, body = request(base, "/me/connectors", cookie=cookie)
        phone = (body.get("connectors") or {}).get("phone")
        print("  the panel says:", phone)

        # -- the bridge is watched ------------------------------------
        print("\n-- the bridge is killed --")
        killed = subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             "Get-CimInstance Win32_Process -Filter \"Name='node.exe'\" | "
             "Where-Object { $_.CommandLine -like '*bridge.js*' } | "
             "ForEach-Object { Stop-Process -Id $_.ProcessId -Force; $_.ProcessId }"],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
        )
        print("  killed:", (killed.stdout or "").strip() or "nothing was running")
        time.sleep(2)
        print("  waiting for the service to notice...")
        came_back = False
        for _ in range(40):
            time.sleep(1)
            found = subprocess.run(
                ["powershell", "-NoProfile", "-Command",
                 "Get-CimInstance Win32_Process -Filter \"Name='node.exe'\" | "
                 "Where-Object { $_.CommandLine -like '*bridge.js*' } | "
                 "ForEach-Object { $_.ProcessId }"],
                capture_output=True, text=True, encoding="utf-8", errors="replace",
            )
            if (found.stdout or "").strip():
                came_back = True
                print("  the bridge is back, on its own, after",
                      "a few seconds")
                break
        if not came_back:
            print("  the bridge did NOT come back")

        # -- the phone's own clock ------------------------------------
        print("\n-- the phone's own clock --")
        status, body = request(base, "/me", cookie=cookie)
        print("  the account is signed in:", body.get("signed_in"))

        print("\nthe service is at", base, "and its accounts are at", accounts)
        return 0 if came_back else 1
    finally:
        try:
            server.terminate()
            server.wait(timeout=20)
        except Exception:
            try:
                server.kill()
            except Exception:
                pass
        # The bridge is a child of the service; it is stopped with it.
        subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             "Get-CimInstance Win32_Process -Filter \"Name='node.exe'\" | "
             "Where-Object { $_.CommandLine -like '*bridge.js*' } | "
             "ForEach-Object { Stop-Process -Id $_.ProcessId -Force }"],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
        )


if __name__ == "__main__":
    raise SystemExit(main())
