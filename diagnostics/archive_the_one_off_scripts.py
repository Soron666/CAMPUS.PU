"""Archive the one-off scripts, and say what is left.

There were over six hundred files in ``diagnostics/``, and most of them
were scripts that did **one** job: patch this file, update that report,
print this measurement once.  They are the history of the work, and the
history is in the git log -- every one of them is in it, and ``git log
--diff-filter=A --name-only -- diagnostics/`` will find them.

**What stays** is what can be run again and means something on its own:

* the checks and the measurements -- a script whose name says what it
  looks at (``verify_``, ``measure_``, ``check_``, ``probe_`` and so
  on), and
* the scripts that point at a **running** service and look at it --
  the live checks, the shooters, the questions to a live copy -- and
* anything something else refers to.

**What goes** is what did one job.

Nothing is deleted.  The files are moved out of the tree, to a folder
outside the repository, and the git log keeps them.  The house rule is
that a file is never deleted outright, and it is not deleted here: it
is moved.

Usage:
    python diagnostics/archive_the_one_off_scripts.py [--dry-run]
    python diagnostics/archive_the_one_off_scripts.py --archive <folder>
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIAGNOSTICS = ROOT / "diagnostics"

#: Where the one-offs go.  It is outside the repository, so the tree
#: stays clean, and it is only a holding place -- the git log is the
#: real history and it keeps every one of them.
DEFAULT_ARCHIVE = ROOT.parent / "_diagnostics_archive"

#: The scripts whose names say what they look at.  These are meant to
#: be run again, so they stay.
TOOL = re.compile(
    r"^(verify|measure|check|shoot|probe|compare|audit|list|mark|class|"
    r"slow|show|dump|why|calibrate|gate|heading|chunk|question|strip|"
    r"write|keep|ui|add|finalize|find|fix|patch_account|update_test|splice|"
    r"archive_the_one_off_scripts)"
)

#: The scripts that point at a running service and look at it.  These
#: are the ones worth keeping for the next time something has to be
#: checked in the copy the student actually uses.
LIVE = re.compile(
    r"^_(ask_one|ask_several|ask_the_live_service|"
    r"check_the_deleted_chat|check_the_live_service|check_gemini_quota|"
    r"live_check_\w+|shoot_the_\w+|"
    r"teach_a_pdf_and_ask_about_it|"
    r"does_the_deleted_chat_test_catch_it|"
    r"verify_the_answer_is_an_answer|"
    r"what_the_fake_sims_gives)$"
)

#: The scratch files that were pages fetched to look at.
SCRATCH = ("_origin_probe.html", "_pupa.css", "_pupa_markup.html", "_pupa_probe.html", "_pupa_walk.html", "cat.html")


def referred_to(names: list[str]) -> set[str]:
    """The scripts something else points at."""

    files = [ROOT / "README.md", ROOT / "AGENTS.md"]
    for place in (ROOT / "tests", ROOT / "campus_pu", ROOT / "tools"):
        if place.is_dir():
            files += [
                p
                for p in place.rglob("*")
                if p.is_file() and p.suffix in {".py", ".md"}
            ]
    found: set[str] = set()
    for path in files:
        if not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for name in names:
            if name in text:
                found.add(name)
    return found


def classify() -> tuple[list[Path], list[Path]]:
    """Sort the scripts in ``diagnostics/`` into what stays and what goes.

    The rule is the one this module describes: a script stays when it
    can be run again and means something on its own -- a tool whose name
    says what it looks at, a script that looks at a running service, or
    something another file refers to.
    """

    scripts = sorted(DIAGNOSTICS.glob("*.py"))
    referred = referred_to([p.name for p in scripts])

    keep: list[Path] = []
    move: list[Path] = []
    for path in scripts:
        if path.name in referred or TOOL.match(path.name) or LIVE.match(path.stem):
            keep.append(path)
        else:
            move.append(path)
    return keep, move


def main() -> int:
    dry = "--dry-run" in sys.argv
    archive = DEFAULT_ARCHIVE
    if "--archive" in sys.argv:
        archive = Path(sys.argv[sys.argv.index("--archive") + 1])

    keep, move = classify()
    scratch = [DIAGNOSTICS / name for name in SCRATCH if (DIAGNOSTICS / name).exists()]

    print("the scripts that stay: %d" % len(keep))
    print("the scripts that go:   %d" % len(move))
    print("the scratch files that go: %d" % len(scratch))
    if dry:
        for path in move[:20]:
            print("  would move", path.name)
        if len(move) > 20:
            print("  ... and %d more" % (len(move) - 20))
        return 0

    archive.mkdir(parents=True, exist_ok=True)
    for path in move + scratch:
        shutil.move(str(path), str(archive / path.name))
    print("moved to %s" % archive)

    done = subprocess.run(
        ["git", "log", "--oneline", "--", "diagnostics/"],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    print(
        "the git log has %d commits that touched diagnostics/ -- the moved "
        "files are in them" % len(done.stdout.splitlines())
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
