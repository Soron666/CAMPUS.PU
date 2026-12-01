"""The classroom passage says what each thing is.

The command list was fixed -- a lecture is not an assignment -- but the
model reads the classroom **passage** too, and it put every lecture
under "Assignments for course ...".  The passage said "Material: ..."
and the model wrote "Assignments for course ...".

So the passage now says it plainly, and it says the assignments first:

* an assignment is an assignment;
* a material says **"Material (not an assignment, nothing to hand in)"**,
  because a student told they have work to do that they do not have
  is told something false.

And the passage keeps every kind of thing, because "what is new in the
classroom?" is a question about the materials as well.
"""

from __future__ import annotations

import pathlib

ROOT = pathlib.Path(r"C:\Users\Rasel-HR\.minimax-agent\projects\campus-pu")
PERSONAL = ROOT / "campus_pu" / "personal.py"

EDITS: list[tuple[str, str]] = [
    (
        '''            for work in course.get("assignments") or []:
                # The state is only said when there is one.  "state "
                # with nothing after it reads like a mistake, and the
                # answer quotes it.
                state = f", state {work['state']}" if work.get("state") else ""
                # A material is not an assignment, and the Classwork tab
                # holds both.  Calling a lecture slide an assignment
                # tells the student they have work to do that they do
                # not have.
                lines.append(
                    f"{_WORK_LABELS.get(str(work.get('type') or '').lower(), 'Assignment')}: "
                    f"{work.get('title', '')} -- course "
                    f"{course.get('name', '')}, due {work.get('due') or 'no due date'}"
                    f"{state}"
                )
''',
        '''            # The assignments come first, and the materials after them,
            # and each says what it is.
            #
            # The model put the lectures under "Assignments for course
            # ..." when the passage said "Material: ..." -- so the
            # material says plainly that it is not an assignment.  A
            # student told they have work to do that they do not have
            # is told something false.
            works = list(course.get("assignments") or [])
            for work in sorted(
                works, key=lambda one: 0 if is_assignment(one) else 1
            ):
                # The state is only said when there is one.  "state "
                # with nothing after it reads like a mistake, and the
                # answer quotes it.
                state = f", state {work['state']}" if work.get("state") else ""
                label = _WORK_LABELS.get(
                    str(work.get("type") or "").lower(), "Assignment"
                )
                if not is_assignment(work):
                    label = "Material (not an assignment, nothing to hand in)"
                lines.append(
                    f"{label}: "
                    f"{work.get('title', '')} -- course "
                    f"{course.get('name', '')}, due {work.get('due') or 'no due date'}"
                    f"{state}"
                )
''',
    ),
    (
        '''from . import bilingual
''',
        '''from . import bilingual
from .commands import is_assignment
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
        return True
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
    return 0 if patch(PERSONAL, EDITS, "Material (not an assignment") else 1


if __name__ == "__main__":
    raise SystemExit(main())
