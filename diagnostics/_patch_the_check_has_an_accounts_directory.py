"""The bundle check must not touch the student's own accounts.

The check starts the service out of the extracted copy, and the service
takes the accounts directory from the environment -- which is the
**student's** directory.  So the first run created "bundle-check" in the
student's own accounts, and the second run was answered with "400 Bad
Request" when it tried to create the same account again: six checks
failed for no reason at all, and the bundle was fine.

So the check is given an accounts directory of its own, a new one for
every run, and the student's accounts are never in the way.  A check
that cannot be run twice is not a check.

Usage:
    python diagnostics/_patch_the_check_has_an_accounts_directory.py
"""

from __future__ import annotations

import pathlib
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = pathlib.Path(__file__).resolve().parents[1]


def splice(path: pathlib.Path, old: str, new: str, marker: str) -> None:
    """Put ``new`` in place of ``old``, keeping the file's own line endings."""

    raw = path.read_bytes()
    eol = b"\r\n" if b"\r\n" in raw else b"\n"
    old_bytes = old.replace("\n", eol.decode()).encode("utf-8")
    new_bytes = new.replace("\n", eol.decode()).encode("utf-8")
    if old_bytes not in raw:
        if new_bytes in raw:
            print(f"  already done: {path.name} ({marker})")
            return
        raise SystemExit(f"the text to replace is not in {path.name} ({marker})")
    if raw.count(old_bytes) > 1:
        raise SystemExit(f"the text to replace is not unique in {path.name} ({marker})")
    path.write_bytes(raw.replace(old_bytes, new_bytes, 1))
    print(f"  patched: {path.name} ({marker})")


def main() -> int:
    check = ROOT / "diagnostics" / "verify_bundle.py"

    splice(
        check,
        '''        env = dict(os.environ)
        env["PYTHONPATH"] = str(project)
        env["PYTHONIOENCODING"] = "utf-8"
        server = subprocess.Popen(''',
        '''        env = dict(os.environ)
        env["PYTHONPATH"] = str(project)
        env["PYTHONIOENCODING"] = "utf-8"
        # The check gets an accounts directory of its own, a new one for
        # every run.  Without this the service out of the extracted copy
        # takes the *student's* accounts directory from the environment,
        # creates "bundle-check" in it, and the second run is answered
        # with "400 Bad Request" when it tries to create it again.
        env["CAMPUS_PU_ACCOUNTS_DIR"] = tempfile.mkdtemp(prefix="campus-pu-check-")
        server = subprocess.Popen(''',
        "the check has an accounts directory of its own",
    )

    print("done")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
