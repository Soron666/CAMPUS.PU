"""Package CAMPUS.PU into a single zip a supervisor can unzip and run.

The bundle carries the code, public corpus, evaluation reports and proposal.
The local supplied corpus and its derived index are deliberately omitted:
the launcher builds a fresh index from the shipped corpus on first run.
The embedding model cache and virtual environment are omitted as well.
"""

from __future__ import annotations

import os
import sys
import zipfile
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

#: The project, wherever it happens to sit.  The paths are worked out
#: from this file rather than written down, so the script runs on a
#: machine that has never seen it.
SRC = Path(__file__).resolve().parents[1]
PROJECTS = Path(os.environ.get("CAMPUS_PU_PROJECTS", SRC.parent))
OUT = Path(os.environ.get("CAMPUS_PU_BUNDLE", PROJECTS / "CAMPUS.PU.zip"))
PROPOSAL = Path(
    os.environ.get(
        "CAMPUS_PU_PROPOSAL",
        PROJECTS / "capstone-proposal" / "CAMPUS.PU_Capstone_Proposal.pdf",
    )
)

SKIP_DIRS = {".cache", "__pycache__", ".venv", ".git", ".pytest_cache"}
#: ``node_modules`` is a few hundred megabytes of downloaded packages.
#: The bridge ships as source and the interface gives the one line that
#: installs it, so the packages themselves are never in the archive.
SKIP_DIRS.add("node_modules")
#: ``data`` holds the student accounts -- the encrypted SIMS passwords
#: and, beside them, the master key that decrypts them.  Shipping the
#: key and the ciphertext in the same archive would make the encryption
#: worth nothing, so the whole directory is left out.  It is created on
#: first run, and it belongs to the machine the assistant runs on.
SKIP_NAMES = {"data"}
#: ``whatsapp`` is the linked phone: the WhatsApp session, the token the
#: bridge answers to, and the messages that have come in.  It is the same
#: kind of thing as ``data`` -- it belongs to the machine the assistant
#: runs on, and one of the files in it is the student's own messages in
#: the clear.  It is created on first run.
SKIP_NAMES.add("whatsapp")
#: ``diagnostics/shots`` is the output of the screenshot script, not
#: source.  The pictures belong to whoever is reading the report, not
#: to the supervisor who unzips the bundle.
SKIP_NAMES.add("shots")
#: Student uploads live here, and the built index also contains their text.
#: Exclude both exact paths so neither the files nor a derived copy ships.
SKIP_PATHS = {Path("corpus") / "manual", Path("index")}
#: ``.log`` and ``.err`` are the model server's own output.  They are
#: megabytes of server chatter about recommendation lookups that failed
#: because the machine was offline, and they are worth nothing to
#: anybody reading the submission.
SKIP_SUFFIX = (".pyc", ".pyo", ".log", ".err")
#: A file that must never be in the archive, whatever else happens.
NEVER_SHIP = ("master.key", "accounts.db", ".env")


def _must_not_ship(name: str) -> bool:
    """Whether one file name is private, regardless of letter case."""

    lowered = name.casefold()
    forbidden = {item.casefold() for item in NEVER_SHIP}
    return lowered in forbidden or lowered.startswith(".env")


def main() -> int:
    count = 0
    total = 0
    #: The names already written, in the form the archive stores them.
    #: The archive writes forward slashes whatever the platform uses, so
    #: the comparison has to be made in that form too.
    written: set[str] = set()
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for root, dirs, files in os.walk(SRC):
            relative_root = Path(root).relative_to(SRC)
            dirs[:] = [
                d
                for d in dirs
                if d not in SKIP_DIRS
                and d not in SKIP_NAMES
                and not d.casefold().startswith(".venv")
                and relative_root / d not in SKIP_PATHS
            ]
            for name in files:
                if name.endswith(SKIP_SUFFIX):
                    continue
                if _must_not_ship(name):
                    print(f"refusing to ship {name}")
                    continue
                path = Path(root) / name
                arc = Path("CAMPUS.PU") / path.relative_to(SRC)
                archive.write(path, str(arc))
                written.add(arc.as_posix())
                count += 1
                total += path.stat().st_size

        # The check is made against the archive itself, not against the
        # walk above: a secret that reaches the zip by some other route
        # is still a secret that reached the zip.
        for entry in archive.namelist():
            if _must_not_ship(Path(entry).name):
                raise SystemExit(f"the archive contains {entry}")

        if PROPOSAL.exists():
            # The proposal may already be in the tree -- it is part of the
            # bundle that came in.  Adding it again would put the same
            # name in the archive twice, and a reader who unzips it
            # finds a file they cannot tell apart from its own copy.
            arcname = (Path("CAMPUS.PU") / "docs" / "proposal" / PROPOSAL.name).as_posix()
            if arcname in written:
                print(f"{PROPOSAL.name} is already in the tree; not adding it twice")
            else:
                archive.write(PROPOSAL, arcname)
                count += 1
                total += PROPOSAL.stat().st_size
        else:
            print(f"warning: {PROPOSAL} not found, continuing without it")

    print(
        f"{count} files, {total / 1_048_576:.1f} MB raw "
        f"-> {OUT.stat().st_size / 1_048_576:.1f} MB zip"
    )
    print(OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
