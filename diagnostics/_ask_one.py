"""Ask one question of a service and show **every** event it sends.

The smallest possible probe of a running copy: one question, and the
raw stream of events that comes back.  It is used to see what a service
does when the backend cannot answer, and to check that a copy is alive
at all.

The stream names each event in its own line -- ``event: done`` -- and
the payload follows in the next one, so the name has to be remembered
until the payload arrives.

Usage:
    python _ask_one.py [port] [question]
"""

from __future__ import annotations

import json
import sys
import urllib.request

sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)

PORT = sys.argv[1] if len(sys.argv) > 1 else "8077"
QUESTION = sys.argv[2] if len(sys.argv) > 2 else "when does the library open?"
URL = "http://127.0.0.1:%s/chat" % PORT

body = json.dumps({"question": QUESTION, "session_id": "probe"}).encode("utf-8")
request = urllib.request.Request(
    URL,
    data=body,
    headers={"Content-Type": "application/json"},
)

name = ""
with urllib.request.urlopen(request, timeout=180) as answer:
    for line in answer:
        text = line.decode("utf-8", "replace").strip()
        if text.startswith("event:"):
            name = text[6:].strip()
            continue
        if not text.startswith("data:"):
            continue
        try:
            event = json.loads(text[5:])
        except ValueError:
            print("(unparsed)", text[:300])
            continue
        kind = event.get("type") or name
        if kind == "done":
            payload = event.get("answer") or {}
            print("the answer:", payload.get("answer"))
            print("refused:", payload.get("refused"))
            print("failed:", payload.get("failed"))
            print("error:", payload.get("error"))
            print("backend_notes:", payload.get("backend_notes"))
            print("warnings:", payload.get("warnings"))
        else:
            print("(%s)" % kind, json.dumps(event)[:300])
