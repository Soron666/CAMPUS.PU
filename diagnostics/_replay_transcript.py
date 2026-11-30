"""Replay the eight questions of the transcript against the live service.

    python diagnostics/_replay_transcript.py

The questions are asked in the order the student asked them, in one
conversation, because the follow-ups only mean something in the thread:
"only for my courses" is about the schedule the turn before was about.
"""

from __future__ import annotations

import json
import sys
import urllib.request
from pathlib import Path

BASE = "http://127.0.0.1:8077"
COOKIE = "FrBUNQEy2R4eklKkIu82eMCdO4_bjmKMHOdS20FDhIk"

QUESTIONS = [
    "What is the tuition fee for the BSc in CSE programme?",
    "\u0986\u09ae\u09be\u09b0 \u09ab\u09be\u0987\u09a8\u09be\u09b2 \u09aa\u09b0\u09c0\u0995\u09cd\u09b7\u09be\u09b0 \u09a4\u09be\u09b0\u09bf\u0996 \u0995\u09ac\u09c7?",
    "theory",
    "only 18",
    "give me theory exam routine",
    "only for my courses",
    "I want theory",
    "I dont have ENG 105",
]


def ask(question: str, session: str) -> dict:
    payload = json.dumps({"question": question, "session_id": session}).encode()
    request = urllib.request.Request(
        f"{BASE}/chat",
        data=payload,
        headers={
            "Content-Type": "application/json",
            "Cookie": f"campus_pu_session={COOKIE}",
        },
    )
    answer = ""
    meta: dict = {}
    with urllib.request.urlopen(request, timeout=180) as response:
        event = ""
        for raw in response:
            line = raw.decode("utf-8", "replace").strip()
            if line.startswith("event:"):
                event = line[6:].strip()
            elif line.startswith("data:"):
                body = json.loads(line[5:].strip() or "{}")
                if event == "token":
                    answer += str(body.get("text", ""))
                elif event == "meta":
                    meta = body
                elif event == "done":
                    answer = str(body.get("answer", answer))
    return {"question": question, "answer": answer, "meta": meta}


def main() -> int:
    session = "transcript-replay"
    out: list[str] = []
    for question in QUESTIONS:
        result = ask(question, session)
        out.append("=" * 70)
        out.append("Q: " + result["question"])
        out.append("-" * 70)
        out.append(str(result["answer"])[:2500])
        sources = (result["meta"] or {}).get("sources") or []
        out.append("-" * 70)
        out.append(
            "sources: "
            + ", ".join(
                str(s.get("title", "")) or str(s.get("document", "")) for s in sources
            )
        )
    path = Path(__file__).with_name("_replay_transcript.txt")
    path.write_text("\n".join(out), encoding="utf-8")
    print("written:", path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
