"""Smoke test the running CAMPUS.PU API.

Starts the service on a free port, exercises every endpoint, and prints
what came back.  This is the check that the system works as a service,
not just as a library.

    python scripts/smoke_test.py
"""

from __future__ import annotations

import json
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

# The default Windows console is cp1252 and cannot represent Bangla,
# which the benchmark contains.  Reconfigure once, here, rather than
# sprinkling errors="ignore" through the code.
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except (AttributeError, ValueError):
    pass

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def get(url: str, timeout: float = 20.0) -> tuple[int, str]:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:
            return response.status, response.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as error:
        return error.code, error.read().decode("utf-8", "replace")
    except (urllib.error.URLError, OSError) as error:
        return 0, f"{type(error).__name__}: {error}"


def post(url: str, payload: dict, timeout: float = 180.0) -> tuple[int, str]:
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, response.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as error:
        return error.code, error.read().decode("utf-8", "replace")
    except (urllib.error.URLError, OSError) as error:
        return 0, f"{type(error).__name__}: {error}"


def main() -> int:
    port = free_port()
    base = f"http://127.0.0.1:{port}"
    print(f"starting CAMPUS.PU API on {base}")

    env = {"PYTHONPATH": str(ROOT), "PATH": __import__("os").environ.get("PATH", "")}
    process = subprocess.Popen(
        [sys.executable, "-m", "campus_pu", "serve", "--host", "127.0.0.1", "--port", str(port)],
        cwd=str(ROOT),
        env={**__import__("os").environ, **env},
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )

    failures = 0
    try:
        # wait for the server to come up
        for _ in range(40):
            status, _ = get(f"{base}/health", timeout=2)
            if status == 200:
                break
            time.sleep(0.5)
        else:
            print("server did not start")
            return 1

        print("\nGET /")
        status, body = get(f"{base}/")
        print(f"  {status} {body[:200]}")
        failures += status != 200

        print("\nGET /health")
        status, body = get(f"{base}/health")
        print(f"  {status} {body[:300]}")
        failures += status != 200

        print("\nGET /corpus")
        status, body = get(f"{base}/corpus")
        try:
            documents = json.loads(body).get("documents", [])
            print(f"  {status} {len(documents)} documents")
            for document in documents[:3]:
                print(f"     - {document.get('title')}")
        except json.JSONDecodeError:
            print(f"  {status} {body[:200]}")
        failures += status != 200

        print("\nPOST /search")
        status, body = post(f"{base}/search", {"query": "BSc in CSE credit hours", "top_k": 3})
        try:
            payload = json.loads(body)
            print(f"  {status} confidence={payload.get('confidence')} "
                  f"hits={len(payload.get('hits', []))}")
            for hit in payload.get("hits", [])[:2]:
                print(f"     - {hit.get('locator')}")
        except json.JSONDecodeError:
            print(f"  {status} {body[:200]}")
        failures += status != 200

        print("\nPOST /ask  (answerable)")
        status, body = post(f"{base}/ask", {"question": "How many credits does the BSc in CSE programme have?"})
        try:
            payload = json.loads(body)
            print(f"  {status} refused={payload.get('refused')} "
                  f"confidence={payload.get('confidence')}")
            print(f"  answer: {str(payload.get('answer'))[:260]}")
            citations = payload.get("citations") or {}
            print(f"  citations: {citations.get('supported')}/{citations.get('total')} supported")
            for source in payload.get("sources", [])[:3]:
                print(f"     - [{source.get('label')}] {source.get('locator')}")
            # An answer with no citation is not an answer -- it is a
            # sentence that happened to come back.  A backend that replies
            # with an offer to do work must fail here.
            if not payload.get("refused") and not citations.get("total"):
                print("  FAIL: the answer carried no citation")
                failures += 1
        except json.JSONDecodeError:
            print(f"  {status} {body[:300]}")
            failures += 1
        failures += status != 200

        print("\nPOST /ask  (outside the corpus)")
        status, body = post(f"{base}/ask", {"question": "What is the Wi-Fi password on campus?"})
        try:
            payload = json.loads(body)
            print(f"  {status} refused={payload.get('refused')}")
            print(f"  reason: {payload.get('refusal_reason')}")
        except json.JSONDecodeError:
            print(f"  {status} {body[:300]}")
        failures += status != 200

        print("\nPOST /ask  (invalid body)")
        status, body = post(f"{base}/ask", {"question": ""})
        print(f"  {status} (expected 422)")
        failures += status != 422

    finally:
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()

    print("\n" + "=" * 60)
    if failures:
        print(f"SMOKE TEST FAILED: {failures} check(s) did not pass")
        return 1
    print("SMOKE TEST PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
