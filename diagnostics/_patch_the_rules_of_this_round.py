"""What this round taught, written down so it is not forgotten.

The rules that came out of the work: the due date the Classroom writes,
what "what you have missed" means, a pushback, "show all", the address
of a thing, a file that was read earlier, and the notices.

Usage:
    python diagnostics/_patch_the_rules_of_this_round.py
"""

from __future__ import annotations

import pathlib
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = pathlib.Path(__file__).resolve().parents[1]


def splice(path: pathlib.Path, old: str, new: str, marker: str) -> None:
    """Put ``new`` in place of ``old``, keeping the file's own line endings."""

    raw = path.read_bytes()
    eol = b"\r\n" if b"\r\n" in raw else b"\n"
    old_bytes = old.replace("\n", eol.decode()).encode("utf-8")
    new_bytes = new.replace("\n", eol.decode()).encode("utf-8")
    if old_bytes not in raw:
        if new_bytes in raw:
            print(f"  already done: {path.name} ({marker})")
            return
        raise SystemExit(f"the text to replace is not in {path.name} ({marker})")
    if raw.count(old_bytes) > 1:
        raise SystemExit(f"the text to replace is not unique in {path.name} ({marker})")
    path.write_bytes(raw.replace(old_bytes, new_bytes, 1))
    print(f"  patched: {path.name} ({marker})")


RULES = '''176. **A due date without a year is the day nearest today.** The
    Classroom writes the day it wants the work in the way it shows it
    to the student -- "Dec 12, 6:00 AM" -- and not as an ISO date, so a
    reader that only understood "2026-12-18" dropped every piece of
    pending work: the student was told "nothing is missing" while three
    assignments were waiting for them. So the date is read in the
    spellings the Classroom writes it in, and a date with no year is
    the nearest such day to today. The rule is in one place
    (`commands.as_date`), and the triage reads it from there.
177. **"What you have missed" is everything.** Not only the work: the
    messages that arrived in the groups, the sheets and the meetings
    that came with them, and the files that came to the phone. A
    student who asks what they have missed wants the whole of it, and
    "ask me for them and I will list them" is a second question when
    they asked one. And "nothing is missing" is only said when there is
    nothing -- "I could not look" is a different sentence, and only one
    of the two is true.
178. **A pushback is about the last answer, and is never off topic.**
    "That's wrong" names nothing of the university and nothing of the
    record, so it fell into the third door and was answered with the
    refusal that says the question is outside what this assistant is
    for. It is the student talking about the answer they have just
    read, and the answer to that is to look again -- and, for a list,
    to show the **whole** of it, because the eight lines on the screen
    are a preview and what the student is objecting to is most often
    what the preview left out.
179. **"Show all" is a command.** It names nothing and asks for no
    fact, so it was refused as well. It is now a command of its own,
    and the preview says how to ask for the rest.
180. **Every item and every notice carries the address of the thing it
    is about.** A piece of classroom work carries the classroom page it
    is in -- the course's own id is in the record -- and a message
    carries the sheet or the meeting that came with it. A notice with
    no address of its own opens the panel. A line the student cannot
    open is a line the student has to go and look for.
181. **A group is named by its name and not by its identifier.**
    "120363410108310459@g.us" is not something the student can look up,
    and it says nothing about which class a message was about.
182. **A file that was read on an earlier pass is still a file that
    arrived.** It was skipped -- so it was not read a second time -- and
    so it was never written into the record, and the marks sheet that
    was sitting in the folder was not in the answer to "what have I
    missed". It is read back out of the document it was saved as, so
    the record holds every file that arrived.
183. **The notices say what arrived, and they are looked for every
    thirty seconds.** "3 unread messages in your WhatsApp groups" says
    that something happened and not what; the one line of the newest
    message is what makes the notice worth reading. And a message that
    arrives in a group is a question that is being asked now, and not
    in a minute and a half.
'''


def main() -> int:
    agents = ROOT / "AGENTS.md"

    splice(
        agents,
        '''    entered in the transcript.
## Things that are known to be awkward''',
        '''    entered in the transcript.
''' + RULES + '''## Things that are known to be awkward''',
        "the rules of this round",
    )

    print("done")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
