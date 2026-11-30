"""What this session changed, written down.

The documentation is the student's window into the program, so it has to
say what the program now does -- not what it did.  This session added:

  * the sign-in gate (the page will not answer until you do);
  * PUPA's catalogue of what she can answer;
  * the removal controls: what is stored on this machine, and how to take
    it away;
  * the files that arrive on a phone: read, remembered, answerable;
  * the loaf, the idle, and the greeting outfit;
  * and the taking-out of the white block above the chat box.

Both files are patched rather than rewritten, so the line endings of
each one are kept as they were: README.md is CRLF and QUICKSTART.md is
LF.
"""

from __future__ import annotations

import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent


def patch(name: str, old: str, new: str, marker: str) -> bool:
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

README_GATE_OLD = """  [Your account, and your own record](#your-account-and-your-own-record).
* **The `PUPA` button opens her panel.**"""

README_GATE_NEW = """  [Your account, and your own record](#your-account-and-your-own-record).
* **You have to sign in.** The page will not answer until you do: the
  sign-in card stands where the composer would be, and the composer is
  not there until there is an account. The HTTP `/chat` endpoint stays
  public, because the corpus is public — anybody may ask a question
  about the university.
* **The `PUPA` button opens her panel.**"""

README_BULLETS_OLD = """* **She keeps your chats.** Every conversation is kept with your account,
  so the thread you left is the thread you come back to, and *Earlier
  chats* lists them.

The terminal chat (`run_campus_pu.bat chat`) keeps the same thread."""

README_BULLETS_NEW = """* **She keeps your chats.** Every conversation is kept with your account,
  so the thread you left is the thread you come back to, and *Earlier
  chats* lists them.
* **She tells you what she can answer.** The welcome screen carries the
  catalogue — *your own record*, *the university*, *the tools* — and she
  rotates a tip through her bubble every nineteen seconds while the
  conversation has not started. It is one catalogue on the server, so the
  screen, her bubble and the commands cannot disagree about it. See
  [PUPA, the cat](#pupa-the-cat).
* **She reads the files that arrive on your phone.** An exam notice that
  arrives as a PDF, a marks sheet that arrives as a spreadsheet and a
  noticeboard that arrives as a photograph are all things a university
  says, and all of them are read — with the corpus's own readers, so **a
  picture is read by OCR** — and saved as your own material under the
  file's own name. It can then be answered from, cited by name, and taken
  away again like anything else you supplied. A file that cannot be read
  says why, and is tried again later rather than quietly forgotten.
* **You can take things away.** The account panel has a section, **What
  is stored on this machine**, that lists what is being kept: the
  accounts you have attached, the copies of the documents that have been
  made, and the facts she has learned about you. Each one can be
  detached, removed or forgotten on its own, and the copies can be
  cleared at once. Removing a copy is not the same as detaching the
  account: the first is *"I do not want that here any more"*, the second
  is *"stop bringing it"*.

The terminal chat (`run_campus_pu.bat chat`) keeps the same thread."""

README_PUPA_OLD = """### From the command line"""

README_PUPA_NEW = """### PUPA, the cat

PUPA is drawn in the page — one SVG, no image files, no network — and she
is not a picture of a cat. She walks, she leaps, she turns to face where
she is going, she sits down when she is bored and she licks her paw when
she has finished answering. **Drag her anywhere on the screen** and she
stays where you put her.

* **She sleeps as a loaf.** `@pupa sleep` does not squash the standing
  cat: it puts the standing shape away and draws a **loaf** in its place
  — a low round mound, the head sunk and tipped to one side, the ears
  laid back, the front paws tucked at the corners of the chest, the
  collar and the bell under the chin, and the tail curled round the
  front along the ground. A squashed standing cat has its arms in the
  air and its legs sticking out, which is the one thing a sleeping cat
  never looks like.
* **She is never quite still.** A cat that stands perfectly still is a
  picture of a cat. She breathes, she shifts her weight from one leg to
  the other, her head sways, her eyes blink and glance at something now
  and then, an ear turns, and her tail moves — slowly enough that you
  notice it only when you look for it.
* **She greets you in an outfit.** When you sign in she puts on a party
  hat with a pom and a blue bow tie and says hello, and she goes back to
  her everyday collar after a while. The bow is the deep blue of the
  header, because a bow in the colour of the collar is a bow you cannot
  see.
* **She does not put a white card on the page.** Her speech is words,
  not a white bubble floating above a white chat box: a card with a
  border and a shadow is the one shape on that screen that looks dropped
  there by accident.
* **She says what she can answer.** The welcome screen carries the
  catalogue — *your own record*, *the university*, *the tools* — and she
  rotates a tip through her bubble while nothing else is going on. It is
  one catalogue, in one place on the server, so the screen, her bubble
  and the commands cannot disagree about what she can do.

### From the command line"""

README_API_OLD = """DELETE /api/memory              forget every phrase
GET  /api/pupa/announcements    what PUPA has read, and what she has learned"""

README_API_NEW = """DELETE /api/memory              forget every phrase
DELETE /api/memory?phrase=...   forget one phrase
GET  /api/pupa/announcements    what PUPA has read, and what she has learned
GET  /api/pupa/capabilities     what she can answer: the catalogue, in one place
GET  /api/pupa/cached           the copies of the documents kept on this machine
DELETE /api/pupa/cached         remove every copy
DELETE /api/pupa/cached/{key}   remove one copy"""

README_WHATSAPP_OLD = """**The files are read, not just listed.** A notice that arrives as a PDF,
a marks sheet that arrives as a spreadsheet, and a noticeboard that
arrives as a photograph of a printed page are all things a university
tells its students, and all of them are read with the same readers the
corpus uses — so a scanned PDF is read by OCR, and a spreadsheet is
read as rows. A file that cannot be read says so, with the reason, and
is never reported as an empty file."""

README_WHATSAPP_NEW = """**The files are read, not just listed.** A notice that arrives as a PDF,
a marks sheet that arrives as a spreadsheet, and a noticeboard that
arrives as a photograph of a printed page are all things a university
tells its students, and all of them are read with the same readers the
corpus uses — so a scanned PDF is read by OCR, and a spreadsheet is
read as rows. A file that cannot be read says so, with the reason, and
is never reported as an empty file.

**A file that arrives is remembered.** Its text is saved into the corpus
as your own material, under the file's own name, so it can be answered
from and cited by name — *"The CSE402 viva will be held in the
Examination Hall on the fourth floor of Block B"*, with **Exam
Notice.txt** named in the sources. The same file is not read twice, but
a file that has changed is read again, because a changed size is a
changed file. Both doors end in the same folder: the files the linked
phone drops and the files Meta's webhook delivers."""

README_LAYOUT_OLD = """  announce.py          what PUPA has read, said out loud"""

README_LAYOUT_NEW = """  announce.py          what PUPA has read, said out loud
  capabilities.py      what she can answer: one catalogue, in one place
  media_memory.py      the files that arrive on a phone, read and remembered"""


# ── QUICKSTART.md ────────────────────────────────────────────────────────

QUICK_ACCOUNT_OLD = """The corpus is public, so anybody can ask a university question without
an account. **Your own** record needs one.

Click **Sign in** in the top bar."""

QUICK_ACCOUNT_NEW = """The corpus is public, so anybody may ask a university question from
the command line without an account. The **page** asks you to sign in
before it will answer, because the page is also where *your own* record
lives: the sign-in card stands where the composer would be, and the
composer appears when there is an account.

Click **Sign in** in the top bar."""

QUICK_RULES_OLD = """* a university question never reads your account. "What is the
  attendance *policy*?" is answered from the corpus and never touches
  SIMS."""

QUICK_RULES_NEW = """* a university question never reads your account. "What is the
  attendance *policy*?" is answered from the corpus and never touches
  SIMS.

**What is kept can be taken away.** The account panel has a section,
*What is stored on this machine*: the accounts you have attached, the
copies of the documents that have been made, and the facts she has
learned about you. Each one can be detached, removed or forgotten on its
own, and the copies can be cleared at once.

**The files that arrive on your phone are read.** A notice that arrives
as a PDF, a marks sheet that arrives as a spreadsheet and a noticeboard
that arrives as a photograph are read with the corpus's own readers — so
**a picture is read by OCR** — and saved as your own material under the
file's own name. They can then be answered from, cited by name, and
removed again like anything else you supplied."""


def main() -> int:
    made = 0
    made += patch("README.md", README_GATE_OLD, README_GATE_NEW, "readme-signin-gate")
    made += patch("README.md", README_BULLETS_OLD, README_BULLETS_NEW, "readme-new-bullets")
    made += patch("README.md", README_PUPA_OLD, README_PUPA_NEW, "readme-pupa-section")
    made += patch("README.md", README_API_OLD, README_API_NEW, "readme-api-endpoints")
    made += patch("README.md", README_WHATSAPP_OLD, README_WHATSAPP_NEW, "readme-whatsapp-media")
    made += patch("README.md", README_LAYOUT_OLD, README_LAYOUT_NEW, "readme-layout-modules")
    made += patch("QUICKSTART.md", QUICK_ACCOUNT_OLD, QUICK_ACCOUNT_NEW, "quick-signin-gate")
    made += patch("QUICKSTART.md", QUICK_RULES_OLD, QUICK_RULES_NEW, "quick-removal-and-media")
    print("patches made:", made)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
