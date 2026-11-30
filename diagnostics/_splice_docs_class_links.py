"""What this week added, written down.

Four things, and they are four different parts of the product:

* **The class links.**  A teacher posts the sheet of a class, or the
  meeting of a class, or the Zoom room of a class, in a message on the
  student's own phone.  The assistant finds them, keeps them with the
  student's record, says so when one arrives, and gives the link when
  it is asked for -- and the notification can be clicked.
* **The bubble is back**, and it is not white.  It was taken away
  because it was a white card floating above the chat box; it is the
  colour of the page with the accent mixed into it, with a tail.
* **More of her.**  New clothes for the weather, new moods, new
  animations -- and a cat that behaves like a cat when she is picked
  up: she hangs, wriggles, leans with the hand, and shakes herself off
  when she is put down.
* **The web is for this university.**  It fills a gap in what the
  university published; it is not a general search engine behind a
  university corpus.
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


README_CLASS_OLD = """**Your calendar is your calendar.** The university publishes an academic
calendar, and a question about *your* calendar is never answered with
it. When your calendar cannot be read, the answer says so, says why,
and names the one thing that fixes it.
"""

README_CLASS_NEW = """**Your calendar is your calendar.** The university publishes an academic
calendar, and a question about *your* calendar is never answered with
it. When your calendar cannot be read, the answer says so, says why,
and names the one thing that fixes it.

**The class links your teachers send.** A teacher posts the sheet of a
class, or the meeting of a class, or the Zoom room of a class, in a
message on your linked phone. PUPA finds those links, keeps them with
your record, and tells you when one arrives -- and the notification
opens the link when you click it. Afterwards they are yours to ask for:

```
you> what was the class sheet link?

  The class sheet from CSE403 -- Section 17, posted on 30 November:
  https://docs.google.com/spreadsheets/d/1AbC/edit
```
"""

README_WEB_OLD = """**The corpus comes first.** A question about the university is answered from
the university's own documents, and only when those do not hold the
answer is the open web consulted -- and then the answer says which
page it came from and gives the URL.
"""

README_WEB_NEW = """**The corpus comes first.** A question about the university is answered from
the university's own documents, and only when those do not hold the
answer is the open web consulted -- and then the answer says which
page it came from and gives the URL.

**The web is for this university.** It fills a gap in what the
university published. It is not a general search engine behind a
university corpus: a question about another university, or about the
world, is not answered here at all. (The one exception is the weather
in your own city, which is a lookup of where you are standing rather
than a search.)
"""

QUICK_OLD = """From the same panel you can connect:
"""

QUICK_NEW = """### The class links

A teacher who posts the sheet of a class, or the meeting of a class, or
the Zoom room of a class, in a message on your linked phone -- PUPA
finds the link, tells you it has arrived, and keeps it. The
notification opens the link when you click it, and afterwards you can
simply ask:

```
you> what was the meet link for today's class?
```

**PUPA wears what the day is.** A knitted sweater in the cold, a
raincoat in the monsoon, a nightcap in the small hours. And when you
pick her up she behaves like a cat being carried: she hangs from your
hand, wriggles, leans with the movement, and shakes herself off when
you put her down.

From the same panel you can connect:
"""

AGENTS_OLD = """* **A question about your own calendar is not answered with the
  academic calendar.** The university publishes an academic calendar and
  the student has a calendar of their own, and "what is on my
  calendar?" was answered with the first one while the second could
  not be read -- a confident answer about the wrong calendar. So
  "calendar" is a topic only the record can answer, the way "attendance"
  and "results" are. The narrowing is still on the topic *and* the
  question: "what is the academic calendar?" is not about the student,
  and the corpus answers that one.
"""

AGENTS_NEW = """* **A question about your own calendar is not answered with the
  academic calendar.** The university publishes an academic calendar and
  the student has a calendar of their own, and "what is on my
  calendar?" was answered with the first one while the second could
  not be read -- a confident answer about the wrong calendar. So
  "calendar" is a topic only the record can answer, the way "attendance"
  and "results" are. The narrowing is still on the topic *and* the
  question: "what is the academic calendar?" is not about the student,
  and the corpus answers that one.
* **The web is for this university.** It fills a gap in what the
  university published, and that is all it does. A question about
  another university, or about the world, is not searched and not
  answered: this assistant is for one university and it is not a
  general search engine behind a university corpus. A gap does not open
  the whole web -- it opens this university. See
  `campus_pu/integrations/websearch.py`.
* **A class link is the student's own.** A sheet, a meeting or a Zoom
  room that a teacher posted in a message belongs to that teacher's
  class and to nobody else, so it is kept in the student's record, it is
  announced once when it arrives, and it is given with its address
  when it is asked for. The words that mean one are specific on
  purpose: a bare "link" is the admissions page and not a class link.
  See `campus_pu/class_links.py`.
* **The bubble is not white.** A white card floating above the chat box
  was the one shape in that band with edges, and so the one thing that
  looked dropped there by accident. PUPA's bubble is the colour of the
  page with the accent mixed into it, and it has a tail again.
* **A cat that is picked up hangs.** She does not stand there being
  dragged: the legs let go of the floor, the tail hangs and flicks, the
  ears go back, she wriggles, she leans with the hand, and she shakes
  herself off when she is put down.
"""


def main() -> int:
    made = 0
    made += patch("README.md", README_CLASS_OLD, README_CLASS_NEW, "The class links your teachers send.")
    made += patch("README.md", README_WEB_OLD, README_WEB_NEW, "The web is for this university.")
    made += patch("QUICKSTART.md", QUICK_OLD, QUICK_NEW, "### The class links")
    made += patch("AGENTS.md", AGENTS_OLD, AGENTS_NEW, "The web is for this university.")
    print(f"{made} change(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
