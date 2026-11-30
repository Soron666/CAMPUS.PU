"""Two more rules that the Google work made necessary.

The university publishes an **academic** calendar and the student has a
calendar of their own.  "What is on my calendar?" was answered with the
academic calendar's "0 scheduled activities" while the student's own
calendar could not be read.

And the note has to carry the one thing the student can do: the model
writes the answer, and a model told to explain a page that would not
open says what went wrong and leaves the instruction out.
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


AGENTS_OLD = """* **A Google session is repaired, not reported.** The session Google
  hands out goes stale, and a reader that only says "sign in again"
  makes the student do a job the machine can do: pick the account, type
  the password that is kept encrypted beside the session, and carry on
  reading. Google's own `/CheckCookie` redirect is a step of the
  journey and not a wall -- a reader that reads the address in the
  middle of it declares a live session dead. See
  `campus_pu/integrations/google_pages.py`.
"""

AGENTS_NEW = """* **A Google session is repaired, not reported.** The session Google
  hands out goes stale, and a reader that only says "sign in again"
  makes the student do a job the machine can do: pick the account, type
  the password that is kept encrypted beside the session, and carry on
  reading. Google's own `/CheckCookie` redirect is a step of the
  journey and not a wall -- a reader that reads the address in the
  middle of it declares a live session dead. See
  `campus_pu/integrations/google_pages.py`.
* **A question about your own calendar is not answered with the
  academic calendar.** The university publishes an academic calendar and
  the student has a calendar of their own, and "what is on my
  calendar?" was answered with the first one while the second could
  not be read -- a confident answer about the wrong calendar. So
  "calendar" is a topic only the record can answer, the way "attendance"
  and "results" are. The narrowing is still on the topic *and* the
  question: "what is the academic calendar?" is not about the student,
  and the corpus answers that one.
* **The note has to carry the one thing the student can do.** The model
  writes the answer, and a model told to explain a page that would not
  open says what went wrong and leaves out the instruction. So the
  note goes into the answer as well as under it, and a refusal that
  says "I could not find that in your own record" is replaced by the
  sentence that says the record was found and its page would not open.
"""

README_OLD = """**The password is kept because Google asks for it again.** The session
Google hands out is a session: Google checks it, and every so often it
asks for the password once more. A student who has to type that
password into the panel every few weeks has not really connected
anything — so the reader answers Google's question itself. When Google
asks which account and then for the password, the reader picks your
account and types the password it kept, and carries on reading your
classroom. Nothing is asked of you, and nothing is shown to you.
"""

README_NEW = """**The password is kept because Google asks for it again.** The session
Google hands out is a session: Google checks it, and every so often it
asks for the password once more. A student who has to type that
password into the panel every few weeks has not really connected
anything — so the reader answers Google's question itself. When Google
asks which account and then for the password, the reader picks your
account and types the password it kept, and carries on reading your
classroom. Nothing is asked of you, and nothing is shown to you.

**Your calendar is your calendar.** The university publishes an academic
calendar, and a question about *your* calendar is never answered with
it. When your calendar cannot be read, the answer says so, says why,
and names the one thing that fixes it.
"""


def main() -> int:
    made = 0
    made += patch("AGENTS.md", AGENTS_OLD, AGENTS_NEW, "A question about your own calendar is not answered")
    made += patch("README.md", README_OLD, README_NEW, "Your calendar is your calendar.")
    print(f"{made} change(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
