"""Does the bundle run on a computer it has never seen?

"Run on any PC" is a claim about the *bundle*, and a claim like that is
only worth what a test of it is worth.  So this script does the only
thing that can settle it: it takes the bundle, unpacks it into a
folder with a **different name on a different path**, and then checks
the things that a path-dependent project gets wrong.

The four that matter:

1. **The index must not name the machine that built it.**  An absolute
   path in a shipped index names a folder that does not exist on the
   student's computer, and it puts the builder's own directory into a
   file a supervisor may well open.

2. **The document ids must be the same everywhere.**  They are built
   from the path *relative to the project*, so the index a student
   builds on their own machine is byte-for-byte the index that was
   shipped -- and a citation that points at "about-cse.html" points at
   the same document on every computer.

3. **The launchers must not name a particular computer.**  A launcher
   that finds a Python by a hard-coded path works on exactly one
   machine.

4. **And it has to actually work there.**  The service is started from
   the unpacked copy, on its own path, and asked a real question.

Usage:
    python diagnostics/verify_portable.py [path-to-zip]
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

# The bundle is expected beside the project folder, but the location can be
# given with CAMPUS_PU_BUNDLE. Nothing here names a particular computer.
PROJECTS = Path(__file__).resolve().parents[2]
DEFAULT_ZIP = Path(os.environ.get("CAMPUS_PU_BUNDLE", PROJECTS / "CAMPUS.PU.zip"))

FAILURES: list[str] = []


def check(label: str, ok: bool, detail: str = "") -> None:
    print(f"  [{'PASS' if ok else 'FAIL'}] {label}" + (f"  -- {detail}" if detail else ""))
    if not ok:
        FAILURES.append(label)


def run(cmd: list[str], cwd: Path, timeout: int = 900, env_extra: dict | None = None) -> tuple[int, str]:
    env = dict(os.environ)
    env["PYTHONPATH"] = str(cwd)
    env["PYTHONIOENCODING"] = "utf-8"
    if env_extra:
        env.update(env_extra)
    try:
        result = subprocess.run(
            cmd,
            cwd=str(cwd),
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        return 1, "timed out"
    return result.returncode, (result.stdout or "") + (result.stderr or "")


def doc_ids(index_dir: Path) -> list[str]:
    path = index_dir / "documents.json"
    if not path.exists():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    return [entry.get("doc_id", "") for entry in data]


def document_paths(index_dir: Path) -> list[str]:
    path = index_dir / "documents.json"
    if not path.exists():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    return [str(entry.get("path", "")) for entry in data]


def main() -> int:
    archive = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_ZIP
    if not archive.exists():
        print(f"{archive} not found")
        return 1

    print(f"bundle: {archive}  ({archive.stat().st_size / 1_048_576:.1f} MB)")

    with tempfile.TemporaryDirectory(prefix="another pc - ") as folder:
        # A path that is not this project's path, with a space and a
        # different name in it, because "C:\\Temp\\x" is easy to get
        # right by accident.
        root = Path(folder) / "Student Laptop" / "CAMPUS.PU"
        root.mkdir(parents=True)
        with zipfile.ZipFile(archive) as zf:
            zf.extractall(root)
        project = root / "CAMPUS.PU"
        if not project.is_dir():
            project = root
        print(f"unpacked into {project}\n")

        print("-- 1. the index does not name the machine that built it --")
        shipped = doc_ids(project / "index")
        check("the bundle ships an index", bool(shipped), f"{len(shipped)} documents")
        paths = document_paths(project / "index")
        absolute = [p for p in paths if re.match(r"^[A-Za-z]:[\\/]|^[\\/]", p)]
        check(
            "no document path in the index is absolute",
            not absolute,
            ", ".join(absolute[:3]),
        )
        check(
            "the paths are relative to the project",
            all(p.startswith(("corpus", "data", "index")) or "/" in p for p in paths[:5]),
            ", ".join(paths[:2]),
        )

        print("\n-- 2. and it works there --")
        port = 8137
        env = dict(os.environ)
        env["PYTHONPATH"] = str(project)
        env["PYTHONIOENCODING"] = "utf-8"
        server = subprocess.Popen(
            [sys.executable, "-m", "campus_pu", "web", "--host", "127.0.0.1", "--port", str(port)],
            cwd=str(project),
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        try:
            base = f"http://127.0.0.1:{port}"
            payload = None
            for _ in range(60):
                try:
                    with urllib.request.urlopen(base + "/health", timeout=5) as response:
                        payload = json.loads(response.read().decode("utf-8"))
                    break
                except (urllib.error.URLError, OSError):
                    time.sleep(1.0)
            check("the service starts on the other machine", payload is not None, base)
            if payload:
                check(
                    "it reports the shipped corpus",
                    payload.get("corpus", {}).get("documents") == len(shipped),
                    f"{payload.get('corpus', {}).get('documents')} documents",
                )

            body = json.dumps({"question": "What is the tuition fee for the BSc in CSE programme?"}).encode("utf-8")
            request = urllib.request.Request(
                base + "/ask", data=body, headers={"Content-Type": "application/json"}
            )
            answer = {}
            try:
                with urllib.request.urlopen(request, timeout=300) as response:
                    answer = json.loads(response.read().decode("utf-8"))
            except Exception as error:  # noqa: BLE001 - reported, not raised
                answer = {"error": str(error)}
            text = str(answer.get("answer") or "")
            check("it answers a real question", bool(text), text[:100].replace("\n", " "))
            check(
                "the answer is an answer, not a refusal",
                "could not find that" not in text.lower(),
                text[:100].replace("\n", " "),
            )
            check("the answer carries its sources", bool(answer.get("sources")), f"{len(answer.get('sources') or [])} sources")
        finally:
            server.terminate()
            try:
                server.wait(timeout=15)
            except subprocess.TimeoutExpired:
                server.kill()

        print("\n-- 3. the document ids are the same on another machine --")
        # The ids are built from the relative path, so the embedding
        # backend does not matter; the hash backend needs no model and no
        # network, which is what makes this test runnable offline.  It
        # is done *after* the service has been asked a question, because
        # a hash index is a poor index and the assistant would refuse
        # questions it can answer.
        code, out = run(
            [sys.executable, "-m", "campus_pu", "ingest"],
            project,
            env_extra={"CAMPUS_PU_EMBEDDING_BACKEND": "hash"},
        )
        check("the corpus rebuilds there", code == 0, out.strip().splitlines()[-1][:120] if out.strip() else "")
        rebuilt = doc_ids(project / "index")
        check(
            "the rebuilt index has the same document ids",
            shipped == rebuilt,
            f"{len(shipped)} shipped, {len(rebuilt)} rebuilt, "
            f"{len(set(shipped) & set(rebuilt))} in common",
        )

        print("\n-- 4. the launchers do not name a particular computer --")
        for name in ("run_campus_pu.bat", "run_campus_pu.sh"):
            check(f"{name} is in the bundle", (project / name).exists())
        bat = project / "run_campus_pu.bat"
        if bat.exists():
            text = bat.read_text(encoding="utf-8", errors="replace")
            offenders = [
                line.strip()
                for line in text.splitlines()
                if re.search(r"Users\\\\|Rasel|minimax-agent", line, re.I)
            ]
            check(
                "the Windows launcher names no particular machine",
                not offenders,
                " | ".join(offenders[:2]),
            )
        sh = project / "run_campus_pu.sh"
        if sh.exists():
            text = sh.read_text(encoding="utf-8", errors="replace")
            offenders = [
                line.strip()
                for line in text.splitlines()
                if re.search(r"/Users/|Rasel|minimax-agent", line, re.I)
            ]
            check(
                "the POSIX launcher names no particular machine",
                not offenders,
                " | ".join(offenders[:2]),
            )
            bash = shutil_which("bash")
            if bash:
                code, out = run([bash, "-n", str(sh)], project, timeout=60)
                check("the POSIX launcher parses", code == 0, out.strip()[:160])

    print()
    if FAILURES:
        print(f"FAILED: {len(FAILURES)} check(s): {FAILURES}")
        return 1
    print("The bundle runs on a machine it has never seen.")
    return 0


def shutil_which(name: str) -> str:
    from shutil import which

    return which(name) or ""


if __name__ == "__main__":
    raise SystemExit(main())
