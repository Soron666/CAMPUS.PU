"""What this session changed, written down.

The Google session went stale and the assistant said so; now it repairs
it.  Three things, and all three are in the code:

* **A stale session is repaired, not reported.**  The session Google
  hands out is a session: Google checks it, and every so often it asks
  for the password again.  The reader answers that question -- the
  account, then the password -- and carries on reading.
* **The password is kept, encrypted, beside the session.**  A student
  who has to type their Google password into the panel every few weeks
  has not really connected anything.
* **A cookie check is not a wall.**  Google sends every browser to
  ``/CheckCookie`` on the way to a page; a reader that reads the
  address in the middle of it declares a live session dead.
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


# ── README.md ────────────────────────────────────────────────────────────

README_OLD = """So the connector signs in the way a browser does: your Google address and
your Google password, posted to Google's own sign-in form. What is kept
is the session that comes back — **never the password**. The classroom
and the calendar are then read out of your own pages with that session.
"""

README_NEW = """So the connector signs in the way a browser does: your Google address and
your Google password, posted to Google's own sign-in form. What is kept
is the session that comes back, and — encrypted, in the same place, and
never shown again — the password beside it. The classroom and the
calendar are then read out of your own pages with that session.

**The password is kept because Google asks for it again.** The session
Google hands out is a session: Google checks it, and every so often it
asks for the password once more. A student who has to type that
password into the panel every few weeks has not really connected
anything — so the reader answers Google's question itself. When Google
asks which account and then for the password, the reader picks your
account and types the password it kept, and carries on reading your
classroom. Nothing is asked of you, and nothing is shown to you.

The **Sign in again** button on the Google card is there for the times
you want to do it yourself: press it and a browser window opens with
Google's own form, or leave the password box empty and the assistant
signs in with the password it kept. The cookies that are alive after a
reading are the ones that are kept, so the session is not written down
once and left to go stale.
"""

README_API_OLD = """PUT  /me/connectors/{name}     {"account", "secret", "extra"}
DELETE /me/connectors/{name}"""
README_API_NEW = """PUT  /me/connectors/{name}     {"account", "secret", "extra"}
POST /me/connectors/google/reconnect   sign in again, in a browser
DELETE /me/connectors/{name}"""

# ── QUICKSTART.md ────────────────────────────────────────────────────────

QUICK_OLD = """## What the student needs to do
"""
QUICK_NEW = """## What the student needs to do

Google asks for the password again every so often — the session it
hands out is a session, and Google checks it. The assistant answers
that by itself, because the password is kept encrypted beside the
session. If you would rather do it yourself, the Google card has a
**Sign in again** button and a password box: press the button and a
browser window opens with Google's own form in it.
"""

# ── AGENTS.md ────────────────────────────────────────────────────────────

AGENTS_OLD = """## The rules of the house
"""
AGENTS_NEW = """## The rules of the house

**A Google session is repaired, not reported.** The session Google
hands out goes stale, and a reader that only says "sign in again" makes
the student do a job the machine can do: pick the account, type the
password that is kept encrypted beside the session, and carry on
reading. Google's own ``/CheckCookie`` redirect is a step of the
journey and not a wall — a reader that reads the address in the middle
of it declares a live session dead.

"""


def main() -> int:
    made = 0
    made += patch("README.md", README_OLD, README_NEW, "The password is kept because Google asks for it again.")
    made += patch("README.md", README_API_OLD, README_API_NEW, "/me/connectors/google/reconnect")
    made += patch("QUICKSTART.md", QUICK_OLD, QUICK_NEW, "Sign in again")
    made += patch("AGENTS.md", AGENTS_OLD, AGENTS_NEW, "A Google session is repaired, not reported.")
    print(f"{made} change(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
