"""What does the doctor say about a clean extraction of the bundle?

The bundle check allows one complaint -- no Gemini API key -- and
nothing else.  The accounts live in one place on the machine now, so
the extracted copy finds the student's key there, and the doctor has
something else to say.  This says what it is.
"""

from __future__ import annotations

import pathlib
import subprocess
import sys
import tempfile
import zipfile

ARCHIVE = pathlib.Path(r"C:\Users\Rasel-HR\.minimax-agent\projects\CAMPUS.PU.zip")


def main() -> int:
    folder = tempfile.mkdtemp(prefix="campuspu-doctor-")
    root = pathlib.Path(folder)
    with zipfile.ZipFile(ARCHIVE) as archive:
        archive.extractall(root)
    project = root / "CAMPUS.PU"
    result = subprocess.run(
        [sys.executable, "-m", "campus_pu", "doctor"],
        cwd=str(project),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=600,
    )
    out = (result.stdout or "") + (result.stderr or "")
    print(out)
    print("the problems:")
    for line in out.splitlines():
        if line.strip().startswith("- "):
            print("   ", line.strip())
    print("the extracted copy is at:", project)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
