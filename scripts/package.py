"""Package CAMPUS.PU into a single zip a supervisor can unzip and run.

The bundle carries the code, the corpus, the built index, the evaluation
reports and the proposal PDF.  It leaves out the embedding model cache
(67 MB) and the embedding model is re-downloaded on first run, and the
virtual environment, which the launcher recreates if it is missing.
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
#: ``data`` holds the student accounts -- the encrypted SIMS passwords
#: and, beside them, the master key that decrypts them.  Shipping the
#: key and the ciphertext in the same archive would make the encryption
#: worth nothing, so the whole directory is left out.  It is created on
#: first run, and it belongs to the machine the assistant runs on.
SKIP_NAMES = {"data"}
#: ``diagnostics/shots`` is the output of the screenshot script, not
#: source.  The pictures belong to whoever is reading the report, not
#: to the supervisor who unzips the bundle.
SKIP_NAMES.add("shots")
#: ``.log`` and ``.err`` are the model server's own output.  They are
#: megabytes of server chatter about recommendation lookups that failed
#: because the machine was offline, and they are worth nothing to
#: anybody reading the submission.
SKIP_SUFFIX = (".pyc", ".pyo", ".log", ".err")
#: A file that must never be in the archive, whatever else happens.
NEVER_SHIP = ("master.key", "accounts.db")


def main() -> int:
    count = 0
    total = 0
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for root, dirs, files in os.walk(SRC):
            dirs[:] = [d for d in dirs if d not in SKIP_DIRS and d not in SKIP_NAMES]
            for name in files:
                if name.endswith(SKIP_SUFFIX):
                    continue
                if name in NEVER_SHIP:
                    print(f"refusing to ship {name}")
                    continue
                path = Path(root) / name
                arc = Path("CAMPUS.PU") / path.relative_to(SRC)
                archive.write(path, str(arc))
                count += 1
                total += path.stat().st_size

        # The check is made against the archive itself, not against the
        # walk above: a secret that reaches the zip by some other route
        # is still a secret that reached the zip.
        for entry in archive.namelist():
            if Path(entry).name in NEVER_SHIP:
                raise SystemExit(f"the archive contains {entry}")

        if PROPOSAL.exists():
            archive.write(
                PROPOSAL,
                str(Path("CAMPUS.PU") / "docs" / "proposal" / PROPOSAL.name),
            )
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
