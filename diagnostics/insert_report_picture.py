"""Add the picture limitation to section 5.46 and the invariants.

The report is CRLF, so it is edited with a script that keeps the line
endings exactly as they are.
"""

from __future__ import annotations

import sys
from pathlib import Path

REPORT = Path(__file__).resolve().parents[1] / "docs" / "BUILD_REPORT.md"

ANCHOR = """If the picture cannot be read -- no vision model installed, an image the
model will not describe -- the door says so, and says what would fix
it. It does not offer an empty document as though it had worked.
"""

ADDITION = """
**And what a small vision model does to a registration code.** The
picture is read by `moondream`, a 1.7 GB model that can see. It reads
the *shape* of the writing and gets most of it -- and it does not get
every character right. Two runs of the same notice, with the same
picture, produced two different readings of the same line:

```
asked for      : CSE322 laboratory registration code is CSE-LAB-441
read as        : CSSE-232 Laboratory Registration Code is CSSE-Lab-41
read as        : Deptment of Computer Science and Engineer Presidencity
                 University The CSSE-Lab-41 The CSSE-Lab-41
```

That is not a bug to be hidden and it is not a bug in the code. It is
what a small vision model does with a small amount of handwriting-like
print on a CPU, and the document says so: it opens with the picture it
came from and closes with the model that read it, so a citation to it
points at "read from the picture you supplied by moondream" and not at
anything the university published.

The consequence for the student is worth stating plainly: **a picture
is a way in for a document the assistant can read and cite; it is not
a way of getting an exact string.** For a registration code that has
to be right, type it -- the pasted-text door is two fields away and
takes five seconds. The picture door earns its place for the things a
student cannot retype: a notice on a door, a photograph of a
schedule, a screenshot of a form.

The other half of the finding is about *retrieval*, and it is a good
one. The reading was found first for the words that are only in it --
"CSSE-Lab-41" returned it as the top hit, ahead of the department's
own Computer Lab page -- and it lost to those pages for a query made of
common words like "Computer Science and Engineering University", which
is the right answer to that question and the wrong test of this one.
The reading is a real passage in the index, competing on the same
terms as everything else.
"""

MARKER = "## 5.46 The \"teach it\" panel took text, which is not what a student has"


def main() -> int:
    raw = REPORT.read_text(encoding="utf-8", newline="")
    newline = "\r\n" if "\r\n" in raw else "\n"

    anchor = ANCHOR.replace("\n", newline)
    if anchor not in raw:
        print("the anchor was not found")
        return 1
    raw = raw.replace(anchor, anchor + ADDITION.replace("\n", newline), 1)

    REPORT.write_text(raw, encoding="utf-8", newline="")
    print("updated")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())
