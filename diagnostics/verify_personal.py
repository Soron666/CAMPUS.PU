"""Verify the personal layer end to end, without a real SIMS account.

The point of this script is to prove the whole path -- sign up, connect
SIMS, ask a personal question, get an answer that cites the student's
own record -- without anybody's actual credentials.

SIMS is replaced with a stub that answers as SIMS would, and the stub
counts how many times it was called.  That count is the interesting
number: a question about the university's attendance *policy* must not
reach the student's account at all, and a second student's question must
not see the first student's attendance.
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient  # noqa: E402

from campus_pu.api.app import create_app  # noqa: E402
from campus_pu.config import Settings  # noqa: E402
from campus_pu.integrations import sims as sims_api  # noqa: E402

PASSED = 0
FAILED = 0


def check(label: str, condition: bool, detail: str = "") -> None:
    global PASSED, FAILED
    if condition:
        PASSED += 1
        print(f"  PASS  {label}")
    else:
        FAILED += 1
        print(f"  FAIL  {label}" + (f" -- {detail}" if detail else ""))


# ----------------------------------------------------------------------
# the stub
# ----------------------------------------------------------------------

CALLS: list[dict] = []


class StubSession:
    """A SIMS session that answers without a network."""

    def __init__(self, username: str, base_url: str = "http://sims.presidency.edu.bd"):
        self.username = username
        self.facts: list[sims_api.Fact] = []
        self.pages: list[dict] = []

    def login(self, password: str) -> "StubSession":
        CALLS.append({"username": self.username, "password": password})
        return self

    def read(self, paths=None) -> list[sims_api.Fact]:
        # The values carry the account they came from.  That is what
        # makes a leak visible: if one student's answer ever contains
        # another student's name, it shows up in the text.
        self.facts = [
            sims_api.Fact(
                section="attendance",
                label="Attendance",
                value=f"{self.username} has 87 percent attendance",
                source=self.username,
            ),
            sims_api.Fact(section="attendance", label="Classes missed", value="4",
                          source=self.username),
            sims_api.Fact(section="results", label="CGPA", value="3.62", source=self.username),
        ]
        return self.facts

    def to_dict(self) -> dict:
        return {
            "username": self.username,
            "base_url": "http://sims.presidency.edu.bd",
            "facts": [fact.to_dict() for fact in self.facts],
            "pages": [],
        }


sims_api.SimsSession = StubSession


# ----------------------------------------------------------------------
# the checks
# ----------------------------------------------------------------------


def main() -> int:
    root = Path(tempfile.mkdtemp())
    settings = Settings.from_env()
    settings.llm_provider = "extractive"
    # The real corpus and index -- the question has to be answered by
    # the real retriever -- but a throwaway account database, so the
    # diagnostic never touches the real one.
    settings.accounts_db = root / "accounts.db"
    settings.accounts_key = root / "master.key"
    app = create_app(settings)
    client = TestClient(app)

    print("\n--- accounts ---")
    response = client.post(
        "/signup",
        json={
            "name": "Soron",
            "email": "soron@pu.edu.bd",
            "password": "hunter2hunter2",
        },
    )
    check("sign-up works", response.status_code == 200, response.text[:200])
    check("the session is signed in", client.get("/me").json()["signed_in"] is True)

    response = client.put(
        "/me/connectors/sims",
        json={"account": "soron", "secret": "the-real-password", "verify": False},
    )
    check("SIMS can be connected", response.status_code == 200, response.text[:200])
    status = client.get("/me/connectors").json()["connectors"]["sims"]
    check("SIMS reports as connected", status.get("connected") is True)
    check(
        "the password is never echoed",
        "the-real-password" not in json.dumps(status),
        json.dumps(status),
    )

    print("\n--- a personal question ---")
    CALLS.clear()
    response = client.post("/chat", json={"question": "What is my attendance?", "session_id": "s1"})
    text = response.text
    check("the chat answers", response.status_code == 200, text[:200])
    check("the SIMS account was read", len(CALLS) == 1, str(CALLS))
    check("the right credentials were used", CALLS and CALLS[0]["username"] == "soron")
    check(
        "the SIMS password reached SIMS and was not echoed back",
        "the-real-password" not in text,
        text[:400],
    )
    check("the answer cites the personal record", "[P1]" in text, text[:600])
    check("the answer carries the personal authority", '"authority": "personal"' in text)

    print("\n--- a university question ---")
    CALLS.clear()
    response = client.post(
        "/chat", json={"question": "What is the attendance policy?", "session_id": "s2"}
    )
    check("the university question is answered", response.status_code == 200)
    check(
        "the student's own account was NOT read for it",
        len(CALLS) == 0,
        f"{len(CALLS)} calls: {CALLS}",
    )

    print("\n--- scoping ---")
    other = TestClient(app)
    other.post(
        "/signup",
        json={"name": "Another", "email": "another@pu.edu.bd", "password": "hunter2hunter2"},
    )
    other.put(
        "/me/connectors/sims",
        json={"account": "another", "secret": "another-password", "verify": False},
    )
    CALLS.clear()
    response = other.post("/chat", json={"question": "What are my results?", "session_id": "s1"})
    check("the second student is answered", response.status_code == 200)
    check(
        "the second student's own account was read",
        CALLS and CALLS[0]["username"] == "another",
        str(CALLS),
    )
    check(
        "the first student's record did not leak",
        "soron has 87 percent" not in response.text,
        response.text[:400],
    )
    check(
        "the second student's own record is in the answer",
        "another has 87 percent" in response.text or "3.62" in response.text,
        response.text[:400],
    )

    print("\n--- signed out ---")
    anonymous = TestClient(app)
    response = anonymous.post("/chat", json={"question": "What is my attendance?", "session_id": "s9"})
    check("a signed-out request is still served", response.status_code == 200)
    check(
        "a signed-out request reaches no account",
        "'authority': 'personal'" not in response.text.replace('"', "'"),
    )
    response = anonymous.get("/personal/summary")
    check("the personal summary needs an account", response.status_code == 401)

    print("\n--- the conversation is per account ---")
    first_history = client.get("/chat/history?session_id=s1").json()["turns"]
    second_history = other.get("/chat/history?session_id=s1").json()["turns"]
    check("the first student has their own thread", len(first_history) >= 1)
    check(
        "the second student's thread is their own",
        len(second_history) == 1
        and second_history[0]["question"] == "What are my results?",
        f"{len(second_history)} turns: {[t['question'] for t in second_history]}",
    )
    check(
        "the first student's question is not in it",
        all(t["question"] != "What is my attendance?" for t in second_history),
    )

    print("\n--- the share door ---")
    response = client.post("/personal/share", json={"text": "Your attendance is 87 percent."})
    check("the WhatsApp link is produced", response.status_code == 200)
    check("it points at WhatsApp", response.json().get("url", "").startswith("https://wa.me/"))

    print("\n--- the record summary ---")
    response = client.get("/personal/summary")
    check("the summary is served", response.status_code == 200, response.text[:200])
    summary = response.json()
    check(
        "it carries the SIMS record, grouped",
        bool(summary.get("sims")),
        str(summary.get("sims"))[:200],
    )
    attendance = " ".join(summary.get("sims", {}).get("attendance", []))
    check(
        "the attendance is in it",
        "87 percent" in attendance,
        attendance[:200],
    )
    check(
        "it reports the other connectors as not connected",
        summary["connectors"]["google"]["connected"] is False
        and summary["connectors"]["zoom"]["connected"] is False,
        str(summary["connectors"]),
    )

    print("\n--- the doors that need a connection say so ---")
    response = client.post(
        "/personal/meet", json={"title": "Study group", "start": "2026-03-09T10:00:00+06:00"}
    )
    check("a Meet link needs Google", response.status_code == 400, response.text[:200])
    check(
        "and it says which connection is missing",
        "Google" in response.json().get("detail", ""),
        response.text[:200],
    )
    response = client.post("/personal/zoom", json={"topic": "Study group"})
    check("a Zoom meeting needs Zoom", response.status_code == 400, response.text[:200])
    check(
        "and it says which connection is missing",
        "Zoom" in response.json().get("detail", ""),
        response.text[:200],
    )
    response = client.get("/me/google/authorise")
    check("the Google consent URL needs a client id", response.status_code == 400)
    response = client.get("/personal/links")
    check(
        "the quick links are all there",
        response.status_code == 200
        and all(
            response.json().get(name)
            for name in ("meet", "zoom", "classroom", "sms")
        ),
        response.text[:200],
    )

    print(f"\n{PASSED} passed, {FAILED} failed")
    return 0 if FAILED == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
