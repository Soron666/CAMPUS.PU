"""A look at the two new commands, with a record that has something in it.

It builds a record the way a student's own account would look -- a
class, an assignment due tomorrow, a class later today, a reminder, a
group with unread messages and one important item -- and prints what
**Today** and **Plan** say about it.  A command that reads a record is
only as good as the record it was shown, so this is the record it was
shown.
"""

from __future__ import annotations

import datetime
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from campus_pu.commands import COMMANDS, Records  # noqa: E402

today = datetime.date.today()
tomorrow = today + datetime.timedelta(days=2)
next_week = today + datetime.timedelta(days=5)


def build() -> Records:
    return Records(
        courses=[
            {
                "name": "CSE401",
                "section": "A",
                "teacher": "Dr. Rahman",
                "assignments": [
                    {
                        "title": "Lab report 3",
                        "due": tomorrow.isoformat(),
                        "state": "NOT_TURNED_IN",
                        "course": "CSE401",
                    },
                    {
                        "title": "Quiz 2",
                        "due": next_week.isoformat(),
                        "state": "NOT_TURNED_IN",
                        "course": "CSE401",
                    },
                    {
                        "title": "Handed in already",
                        "due": today.isoformat(),
                        "state": "TURNED_IN",
                        "course": "CSE401",
                    },
                ],
            }
        ],
        events=[
            {
                "title": "CSE401 Lab",
                "start": f"{today.isoformat()}T14:00:00+06:00",
                "location": "Room 402",
                "meet_link": "https://meet.google.com/abc-defg-hij",
            },
            {
                "title": "ENG 105",
                "start": (today + datetime.timedelta(days=1)).isoformat() + "T10:00:00+06:00",
                "location": "",
                "meet_link": "",
            },
        ],
        groups=[{"name": "CSE401 batch", "unread": 3}],
        messages=[],
        reminders=[
            {"text": "submit the ENG 105 assignment", "at": _stamp(today), "done": False}
        ],
        important=[
            {
                "title": "Mid exam date announced",
                "why": "it says a date",
                "source": "CSE401 batch",
            }
        ],
    )


def _stamp(day: datetime.date) -> float:
    moment = datetime.datetime.combine(day, datetime.time(17, 0))
    return moment.timestamp()


def main() -> int:
    records = build()
    for name in ("today", "plan"):
        command = next(item for item in COMMANDS if item.name == name)
        result = command.run(records)
        print("=" * 72)
        print("the command:", name, "| the title:", result.title)
        print("the source:", result.source)
        print("-" * 72)
        print(result.text)
        print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
