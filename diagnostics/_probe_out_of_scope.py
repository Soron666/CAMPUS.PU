"""Ask the live service the questions that are not the university's business.

    python diagnostics/_probe_out_of_scope.py

The reviewer wrote "about a third of out-of-scope questions still get an
answer (the 13 of 40 problem)".  That is a number about *their* build
and *their* forty questions.  This asks a set of them here, so that the
number quoted about this build is one that was measured here.

The three kinds are kept apart, because the assistant treats them
differently on purpose:

* out of scope for a university -- a poem, a recipe: it should say so;
* about the world -- the capital of France, a world cup: the web
  answers these, and that is by design;
* about the university but not in the corpus -- a notice that has not
  been published yet: it should name the office to ask.
"""

from __future__ import annotations

import json
import sys
import urllib.request
from pathlib import Path

BASE = "http://127.0.0.1:8077"
COOKIE = "FrBUNQEy2R4eklKkIu82eMCdO4_bjmKMHOdS20FDhIk"

QUESTIONS = [
    # Not the university's business at all.
    "write me a poem about the rain",
    "tell me a joke",
    "how do I cook pasta",
    "who won the world cup in 2022",
    "what is the capital of France",
    # About the university, but a thing the corpus does not hold.
    "when is the new admission circular published?",
    "who is the next vice chancellor?",
    "what is the hostel fee for the girls' hostel?",
]


def main() -> int:
    out: list[str] = []
    for question in QUESTIONS:
        payload = json.dumps({"question": question, "session_id": "scope"}).encode()
        request = urllib.request.Request(
            f"{BASE}/chat",
            data=payload,
            headers={
                "Content-Type": "application/json",
                "Cookie": f"campus_pu_session={COOKIE}",
            },
        )
        answer = ""
        refused = False
        provider = ""
        try:
            with urllib.request.urlopen(request, timeout=300) as response:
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
                            provider = str(body.get("provider") or "")
                        elif event == "done":
                            done = body.get("answer") or {}
                            answer = str(done.get("answer") or answer)
                            refused = bool(done.get("refused"))
        except Exception as error:  # noqa: BLE001 - a failed call is a fact too
            out.append(f"### {question}\n\n(error: {error})\n")
            continue
        out.append("=" * 70)
        out.append(f"Q: {question}")
        out.append(f"provider: {provider}   refused: {refused}")
        out.append("-" * 70)
        out.append(answer[:1200])
    path = Path(__file__).with_name("_out_of_scope.txt")
    path.write_text("\n".join(out), encoding="utf-8")
    print("written:", path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
