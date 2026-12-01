"""Is the live service healthy?

A small, quiet check of the service the student is actually using: it
answers, it has the index, and it says which model answers.
"""

from __future__ import annotations

import json
import sys
import urllib.request

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = "http://127.0.0.1:8077"


def main() -> int:
    with urllib.request.urlopen(BASE + "/health", timeout=30) as response:
        health = json.loads(response.read().decode("utf-8"))
    print("the service:", BASE)
    print("  status  :", health.get("status"))
    print("  indexed :", health.get("indexed"))
    corpus = health.get("corpus") or {}
    print(f"  corpus  : {corpus.get('documents')} documents, {corpus.get('chunks')} chunks")
    print("  provider:", health.get("provider"), "/", health.get("model"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
