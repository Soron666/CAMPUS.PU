"""Let the diagnostics find the accounts where the service finds them.

Every one of these checks asks a question **as the student**: it opens
the account database, starts a session, and uses the cookie against the
running service.  They all opened the database **beside the install** --
which was right when every copy of CAMPUS.PU had an accounts database of
its own, and is wrong now that the accounts live in one place on the
machine.  The service reads the shared place, so a session made in the
old file is a session the service has never heard of, and the check asks
its questions as a stranger.

It is worse for the checks that only want the **Gemini key**: the key
lives beside the accounts, so a check that opens the old database looks
for `llm.json` in a folder the key has been moved out of, finds nothing,
and quietly tests the offline answerer instead of the model.

`Settings.from_env()` with no arguments resolves to the shared place on
its own, so the check asks the same question the student asks.

**One file is left alone.**  `_check_the_student_is_still_signed_in.py`
reads the **old** database on purpose -- its whole job is to show that a
session from the old file came across to the shared one -- and it opens
the shared one itself further down.

Run this once; it is atomic per file.
"""

from __future__ import annotations

import pathlib
import re
import sys

DIAGNOSTICS = pathlib.Path(
    r"C:\Users\Rasel-HR\.minimax-agent\projects\campus-pu\diagnostics"
)

#: The file that means to open the old database.
LEFT_ALONE = "_check_the_student_is_still_signed_in.py"

OLD = re.compile(
    r"(?P<name>\w+)\.from_env\(\s*\n"
    r"\s*accounts_db=INSTALL / \"data\" / \"accounts\.db\",\s*\n"
    r"\s*accounts_key=INSTALL / \"data\" / \"master\.key\",\s*\n"
    r"\s*\)"
)

NEW = """# The accounts live in one place on the machine now, and the running
# service reads that place -- so the session is started **there**, or
# the service is asked as a stranger.
settings = Settings.from_env()"""


def main() -> int:
    changed: list[str] = []
    for path in sorted(DIAGNOSTICS.glob("*.py")):
        if path.name == LEFT_ALONE:
            continue
        raw = path.read_bytes().decode("utf-8")
        if "accounts_db=INSTALL" not in raw:
            continue
        crlf = b"\r\n" in raw.encode("utf-8")
        text = raw.replace("\r\n", "\n")
        patched, count = OLD.subn(NEW, text)
        if not count:
            print("NOT MATCHED:", path.name)
            continue
        data = patched.encode("utf-8")
        if crlf:
            data = data.replace(b"\n", b"\r\n")
        path.write_bytes(data)
        changed.append(f"{path.name} ({count})")
    print(f"{len(changed)} files changed:")
    for line in changed:
        print("  ", line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
