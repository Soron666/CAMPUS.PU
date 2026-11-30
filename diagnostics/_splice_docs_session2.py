"""The two remaining documents, with the anchors they actually have.

The first splice guessed at the headings and got them wrong; this one
uses the text that is really there.
"""

from __future__ import annotations

import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent


def patch(name: str, old: str, new: str, marker: str) -> bool:
    """Make one change, once."""

    path = ROOT / name
    text = path.read_bytes().decode("utf-8")
    crlf = "\r\n" in text
    work = text.replace("\r\n", "\n")
    if marker in work:
        print("  already done:", name, marker)
        return False
    if work.count(old) != 1:
        print("  FAILED:", name, "the anchor was found", work.count(old), "times")
        return False
    work = work.replace(old, new)
    if crlf:
        work = work.replace("\n", "\r\n")
    path.write_bytes(work.encode("utf-8"))
    print("  patched:", name, marker)
    return True


# ── QUICKSTART.md ────────────────────────────────────────────────────────

QUICK_OLD = """**Google is read in a browser.** Google's Classroom and Calendar draw
themselves with JavaScript, so the assistant reads them the way you
read them: in Chrome, with your own session, once the page has drawn
itself. That is why your coursework, your due dates and your calendar
appear without any Cloud project or OAuth key.
"""

QUICK_NEW = """**Google is read in a browser.** Google's Classroom and Calendar draw
themselves with JavaScript, so the assistant reads them the way you
read them: in Chrome, with your own session, once the page has drawn
itself. That is why your coursework, your due dates and your calendar
appear without any Cloud project or OAuth key.

**Google asks for the password again every so often.** The session it
hands out is a session, and Google checks it. The assistant answers
that by itself — the password is kept encrypted beside the session —
so you are not sent to the panel every few weeks. If you would rather
do it yourself, the Google card has a **Sign in again** button and a
password box: press the button and a browser window opens with
Google's own form in it, or leave the box empty and the assistant signs
in with the password it kept.
"""

# ── AGENTS.md ────────────────────────────────────────────────────────────

AGENTS_OLD = """* **Never print a credential in full.** Last four characters only -- and not
  even that for a *password*: "four characters of somebody's SIMS password
  is four characters of their password". The interface says "password
  saved" and stops there.
"""

AGENTS_NEW = """* **Never print a credential in full.** Last four characters only -- and not
  even that for a *password*: "four characters of somebody's SIMS password
  is four characters of their password". The interface says "password
  saved" and stops there.
* **A Google session is repaired, not reported.** The session Google
  hands out goes stale, and a reader that only says "sign in again"
  makes the student do a job the machine can do: pick the account, type
  the password that is kept encrypted beside the session, and carry on
  reading. Google's own `/CheckCookie` redirect is a step of the
  journey and not a wall -- a reader that reads the address in the
  middle of it declares a live session dead. See
  `campus_pu/integrations/google_pages.py`.
"""


def main() -> int:
    made = 0
    made += patch("QUICKSTART.md", QUICK_OLD, QUICK_NEW, "Google asks for the password again every so often.")
    made += patch("AGENTS.md", AGENTS_OLD, AGENTS_NEW, "A Google session is repaired, not reported.")
    print(f"{made} change(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
