"""A lecture is not an assignment.

"What assignments do I have?" came back with fifteen things, and
twelve of them were lectures: "Lecture Slide 1", "CSE437 Course
Outline", "Class recording from 22 November 2026".  The student said
the only thing that needed saying: *"this are lectures not
assignment"*.

Google says what kind a piece of coursework is -- ``workType`` in the
API, ``data-stream-item-type`` on the page -- and the reader keeps it.
The command threw it away and called every piece of coursework an
assignment, which tells a student they have work to do that they do
not have.

So the kinds are read now:

* an **assignment** is work the student hands in -- an assignment, a
  question, a quiz, a project;
* a **material** is not -- a lecture slide, a course outline, a
  recording of the class, a topic, an announcement.

And the listing of the student's classrooms counts assignments too,
and the course average leaves the lectures out: a lecture slide has
no mark, and counting it as "no mark yet" is not true.
"""

from __future__ import annotations

import pathlib

ROOT = pathlib.Path(r"C:\Users\Rasel-HR\.minimax-agent\projects\campus-pu")
COMMANDS = ROOT / "campus_pu" / "commands.py"
IMPORTANT = ROOT / "campus_pu" / "important.py"

COMMANDS_EDITS: list[tuple[str, str]] = [
    (
        '''def _every_assignment(courses: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Every assignment of every course, with its course's name on it."""

    items: list[dict[str, Any]] = []
    for course in courses:
        for work in course.get("assignments") or []:
            entry = dict(work)
            entry["course"] = course.get("name", "")
            entry["course_id"] = course.get("id", "")
            items.append(entry)
    return items
''',
        '''#: The kinds of piece of coursework that are work the student hands
#: in.  The Classwork tab holds materials as well as assignments -- a
#: lecture slide, a course outline, a recording of the class -- and
#: calling those assignments tells the student they have work to do
#: that they do not have: "What assignments do I have?" came back with
#: fifteen things, twelve of them lectures.
_ASSIGNMENT_KINDS = frozenset(
    {
        "assignment",
        "question",
        "short_answer_question",
        "multiple_choice_question",
        "quiz",
        "project",
    }
)

#: The kinds that are not work to be handed in.
_MATERIAL_KINDS = frozenset(
    {"material", "topic", "announcement", "course_work", "text", "lesson"}
)

#: The titles that say a thing is a lecture, for when Google did not
#: say what kind it is.
_MATERIAL_TITLES = re.compile(
    r"^(lecture|slide|class recording|course outline|recording|video|handout|notes)\\b",
    re.IGNORECASE,
)


def is_assignment(work: dict[str, Any]) -> bool:
    """Is this piece of coursework work the student hands in?

    Google writes the kind of a piece of coursework in ``workType``
    (the API) and in ``data-stream-item-type`` (the page), and the
    reader keeps it.  A material is not an assignment.
    """

    kind = str(work.get("type") or "").strip().lower()
    if kind in _ASSIGNMENT_KINDS:
        return True
    if kind in _MATERIAL_KINDS:
        return False
    title = str(work.get("title") or "").strip()
    return not _MATERIAL_TITLES.match(title)


def _every_assignment(courses: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Every assignment of every course, with its course's name on it.

    A material is left out: it is not work to be handed in.
    """

    items: list[dict[str, Any]] = []
    for course in courses:
        for work in course.get("assignments") or []:
            if not is_assignment(work):
                continue
            entry = dict(work)
            entry["course"] = course.get("name", "")
            entry["course_id"] = course.get("id", "")
            items.append(entry)
    return items
''',
    ),
    # The classroom listing counts assignments, not everything.
    (
        '''    for course in courses:
        count = len(course.get("assignments") or [])
''',
        '''    for course in courses:
        count = len(
            [work for work in (course.get("assignments") or []) if is_assignment(work)]
        )
''',
    ),
    # The course average leaves the lectures out: a lecture slide has no
    # mark, and counting it as "no mark yet" is not true.
    (
        '''    for work in course.get("assignments") or []:
        mark = _first_number(work, _MARK_FIELDS)
''',
        '''    for work in course.get("assignments") or []:
        if not is_assignment(work):
            continue
        mark = _first_number(work, _MARK_FIELDS)
''',
    ),
]

IMPORTANT_EDITS: list[tuple[str, str]] = [
    (
        '''        for work in course.get("assignments") or []:
            title = str(work.get("title") or "").strip()
            if not title:
                continue
''',
        '''        for work in course.get("assignments") or []:
            # A lecture slide is not work to be done, and it is not
            # important.
            if not is_assignment(work):
                continue
            title = str(work.get("title") or "").strip()
            if not title:
                continue
''',
    ),
    (
        '''from .integrations.whatsapp import group_name as _group_name_of
''',
        '''from .commands import is_assignment
from .integrations.whatsapp import group_name as _group_name_of
''',
    ),
]


def patch(path: pathlib.Path, edits: list[tuple[str, str]], marker: str) -> bool:
    """Apply the edits to one file, keeping the endings it already had."""

    raw = path.read_bytes()
    crlf = raw.count(b"\r\n") > raw.count(b"\n") / 2
    text = raw.decode("utf-8").replace("\r\n", "\n")
    if marker in text:
        print(f"{path.name}: already patched")
        return False
    for old, new in edits:
        if old not in text:
            print(f"{path.name}: NOT FOUND -- {old.splitlines()[0][:70]}")
            return False
        text = text.replace(old, new, 1)
    out = text.replace("\n", "\r\n") if crlf else text
    path.write_bytes(out.encode("utf-8"))
    print(f"{path.name}: patched ({len(edits)} edits)")
    return True


def main() -> int:
    if not patch(COMMANDS, COMMANDS_EDITS, "def is_assignment("):
        return 1
    return 0 if patch(IMPORTANT, IMPORTANT_EDITS, "from .commands import is_assignment") else 1


if __name__ == "__main__":
    raise SystemExit(main())
