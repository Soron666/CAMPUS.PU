"""The account the local diagnostics sign in as.

The diagnostics point at the service running on this machine and sign in
as the student who owns it.  The address is not written here: it is read
from ``data/student_account.txt`` -- a file inside ``data/``, which the
repository ignores, because it belongs to the machine -- or from the
environment.

Nothing here is a secret; the password is.  But a public repository
should not carry a student's university address either, and the account
is the owner's own, so it is read from the machine rather than written
down in the tree.

Usage:
    from find_the_local_account import the_student_account

    STUDENT = the_student_account()
"""

from __future__ import annotations

import os
from pathlib import Path

#: The project root: this file lives in diagnostics/.
ROOT = Path(__file__).resolve().parent.parent

#: The file on the machine that holds the address.
LOCAL_FILE = ROOT / "data" / "student_account.txt"


def the_student_account() -> str:
    """The address of the account the live service knows.

    The address is looked for in the file on the machine first, then in
    the environment, and only then in a placeholder.  So a script that
    cannot find the account says so, rather than carrying somebody's
    address in the repository.
    """

    try:
        text = LOCAL_FILE.read_text(encoding="utf-8").strip()
    except OSError:
        text = ""
    for line in text.splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            return line

    from_env = os.environ.get("CAMPUS_PU_ACCOUNT", "").strip()
    if from_env:
        return from_env

    return "student@presidency.edu.bd"
