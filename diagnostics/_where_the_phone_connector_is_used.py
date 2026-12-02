"""Where is the phone connector used in the backend?

A one-off reading of the tree, so that a change to the phone's
"connected" meaning can be made without breaking something that
depends on it.

Usage:
    python diagnostics/_where_the_phone_connector_is_used.py
"""

from __future__ import annotations

import pathlib
import re
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = pathlib.Path(__file__).resolve().parent.parent

PATTERNS = [
    "PHONE_CONNECTOR",
    '"phone"',
    "'phone'",
    "phone_owner",
    "link_phone",
    "unlink_phone",
]


def main() -> int:
    for path in sorted(ROOT.rglob("*.py")):
        parts = path.parts
        if "node_modules" in parts or ".venv" in parts or "site-packages" in parts:
            continue
        if path.parent.name == "diagnostics":
            continue
        if path.name == "_where_the_phone_connector_is_used.py":
            continue
        try:
            lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            continue
        hits = []
        for number, line in enumerate(lines, 1):
            if any(pattern in line for pattern in PATTERNS):
                hits.append((number, line.strip()))
        if hits:
            print("--", path.relative_to(ROOT))
            for number, line in hits:
                print(f"   {number:5d}: {line[:120]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
