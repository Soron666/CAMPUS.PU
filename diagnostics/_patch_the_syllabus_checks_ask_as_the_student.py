"""Point the two syllabus checks at the place the accounts live in now.

Both checks asked the question "as the signed-in student" by opening the
account database **beside the install** -- which was right when every
copy had an accounts database of its own, and is wrong now that the
accounts live in one place on the machine.  The service reads the shared
place, so a session made in the old file is a session the service has
never heard of, and the check would ask its questions as a stranger.

`Settings.from_env()` with no arguments resolves to the shared place on
its own, so the check asks the same question the student asks.

Run this once; it is atomic per file.
"""

from __future__ import annotations

import pathlib
import sys

DIAGNOSTICS = pathlib.Path(
    r"C:\Users\Rasel-HR\.minimax-agent\projects\campus-pu\diagnostics"
)

OLD = '''    # The accounts live in one place on the machine now, and the running
    # service reads that place -- so the session is started **there**, or
    # the service is asked as a stranger.
    settings = Settings.from_env()
'''

NEW = '''    # The accounts live in one place on the machine now, and the running
    # service reads that place -- so the session is started **there**, or
    # the service is asked as a stranger.
    settings = Settings.from_env()
'''

TARGETS = ("_check_syllabus.py", "_check_syllabus_answer.py")


def patch(text: str) -> str:
    if "the service is asked as a stranger" in text:
        return text  # already done
    if OLD not in text:
        raise SystemExit("the file does not contain what was expected")
    return text.replace(OLD, NEW, 1)


def main() -> int:
    for name in TARGETS:
        path = DIAGNOSTICS / name
        raw = path.read_bytes().decode("utf-8")
        crlf = b"\r\n" in raw.encode("utf-8")
        text = raw.replace("\r\n", "\n")
        patched = patch(text)
        if patched == text:
            print("already done:", name)
            continue
        data = patched.encode("utf-8")
        if crlf:
            data = data.replace(b"\n", b"\r\n")
        path.write_bytes(data)
        print("patched", name)
    return 0


if __name__ == "__main__":
    sys.exit(main())
