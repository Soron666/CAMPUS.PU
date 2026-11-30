"""Throwaway: replay the student's questions through the chat stream."""

import json
import urllib.request

COOKIE = "campus_pu_session=FrBUNQEy2R4eklKkIu82eMCdO4_bjmKMHOdS20FDhIk"
BASE = "http://127.0.0.1:8077"

QUESTIONS = [
    "What is the tuition fee for the BSc in CSE programme?",
    "আমার ফাইনাল পরীক্ষার তারিখ কবে?",
    "theory",
    "only 18",
    "give me theory exam routine",
    "only for my courses",
    "I want theory",
    "I dont have ENG 105",
]


def chat(question: str) -> dict:
    body = json.dumps(
        {"question": question, "account_id": 1, "session_id": "replay"}
    ).encode("utf-8")
    request = urllib.request.Request(
        BASE + "/chat",
        data=body,
        headers={"Content-Type": "application/json", "Cookie": COOKIE},
    )
    answer = {}
    sources = []
    with urllib.request.urlopen(request, timeout=300) as response:
        kind = ""
        for raw in response:
            line = raw.decode("utf-8").strip()
            if line.startswith("event:"):
                kind = line[6:].strip()
                continue
            if not line.startswith("data:"):
                continue
            try:
                event = json.loads(line[5:].strip())
            except json.JSONDecodeError:
                continue
            if kind == "meta":
                sources = event.get("sources") or []
            elif kind == "done":
                answer = event.get("answer") or {}
    return answer, sources


for question in QUESTIONS:
    print("=" * 78)
    print("Q:", question)
    try:
        answer, sources = chat(question)
    except Exception as error:  # noqa: BLE001
        print("  FAILED:", type(error).__name__, error)
        continue
    print("  refused:", answer.get("refused"), "| provider:", answer.get("provider"))
    print("  answer:", (answer.get("answer") or "").strip()[:700])
    for source in sources[:8]:
        print(
            f"    {source.get('label')} "
            f"[{source.get('authority') or source.get('kind') or ''}] "
            f"{source.get('document') or source.get('title') or ''}"
        )
    for warning in answer.get("warnings") or []:
        print("    warning:", warning[:150])
