"""The teach panel's note is findable.

The note the student reads after a file goes up -- the one that says
"indexing", then "ready" -- had no name, so nothing could point at it:
not a test, not a screenshot.  It gets one.

    C:\\Python314\\python.exe diagnostics\\_patch_the_teach_note_has_a_name.py
"""

from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def splice(path: pathlib.Path, old: str, new: str, *, why: str) -> None:
    """Replace ``old`` with ``new``, in the file's own line endings."""

    data = path.read_bytes()
    text = data.decode("utf-8")
    eol = "\r\n" if "\r\n" in text else "\n"
    old_block = old.replace("\n", eol)
    new_block = new.replace("\n", eol)
    if old_block not in text:
        if new_block in text:
            print(f"  already done: {why}")
            return
        raise SystemExit(f"  NOT FOUND in {path.name}: {why}")
    if text.count(old_block) != 1:
        raise SystemExit(f"  ambiguous in {path.name}: {why}")
    path.write_bytes(text.replace(old_block, new_block).encode("utf-8"))
    print(f"  patched: {why}")


def main() -> int:
    web = ROOT / "campus_pu" / "api" / "web" / "app.js"

    splice(
        web,
        '''    var intro = elFrom("div", "correction-note",
      "This does not train the model. It adds a document the assistant " +
      "can read and cite, labelled as yours -- never as an official " +
      "university document. The index is rebuilt afterwards, which takes " +
      "a few seconds, so the next question can reach it.");
    body.appendChild(intro);
''',
        '''    var intro = elFrom("div", "correction-note",
      "This does not train the model. It adds a document the assistant " +
      "can read and cite, labelled as yours -- never as an official " +
      "university document. The index is rebuilt afterwards, which takes " +
      "a few seconds, so the next question can reach it.");
    // The note is named, so that what it says can be pointed at: a test
    // reads it, and a photograph of the panel shows it.
    intro.id = "teachPanelNote";
    body.appendChild(intro);
''',
        why="the teach panel's note has a name",
    )

    print("done")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
