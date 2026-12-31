"""Run 178-question retrieval coverage against only committed public corpus files."""
from __future__ import annotations

import io
import os
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
WORK = Path(tempfile.mkdtemp(prefix="coverage-public-", dir=PROJECT / "build-temp"))
archive = subprocess.run(
    ["git", "-C", str(PROJECT), "archive", "--format=tar", "HEAD", "corpus"],
    check=True,
    stdout=subprocess.PIPE,
).stdout
with tarfile.open(fileobj=io.BytesIO(archive), mode="r:") as tar:
    tar.extractall(WORK)

relative_questions = Path("build-temp") / "questions178.txt"
relative_output = Path("build-temp") / "coverage-sweep-178.md"
env = os.environ.copy()
env["CAMPUS_PU_ROOT"] = str(WORK)
env["CAMPUS_PU_ACCOUNTS_DIR"] = str(WORK / "accounts")
env["CAMPUS_PU_DATA_DIR"] = str(WORK / "data")
env["CAMPUS_PU_WEB_SEARCH"] = "0"

steps = [
    [sys.executable, "-m", "campus_pu", "ingest"],
    [sys.executable, "scripts/coverage_sweep.py", "--extra", str(relative_questions), "--output", str(relative_output)],
]
for command in steps:
    result = subprocess.run(command, cwd=PROJECT, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=1800)
    print("$", " ".join(command))
    print((result.stdout + result.stderr).strip())
    if result.returncode:
        raise SystemExit(result.returncode)
print(f"public corpus root: {WORK}")
print(f"coverage report: {PROJECT / relative_output}")
