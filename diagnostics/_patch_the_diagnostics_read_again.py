"""Put back the name the rewrite took off the front of the comment.

The rewrite replaced the whole ``settings = Settings.from_env(...)`` call
but left the ``settings = `` that came before it, so every file now says
``settings = # The accounts live in one place ...`` and then the call
again.  The fix is one line per file: the name and its ``=`` go, the
comment stays, and the call below it is the whole statement.

This is the correction to `_patch_the_diagnostics_find_the_accounts.py`,
which is left in place as the record of what was done.
"""

from __future__ import annotations

import pathlib
import re
import sys

DIAGNOSTICS = pathlib.Path(
    r"C:\Users\Rasel-HR\.minimax-agent\projects\campus-pu\diagnostics"
)

BROKEN = re.compile(
    r"(?P<indent>[ ]*)(?P<var>\w+) = (?=# The accounts live in one place on the machine now)"
)


def main() -> int:
    changed: list[str] = []
    for path in sorted(DIAGNOSTICS.glob("*.py")):
        raw = path.read_bytes().decode("utf-8")
        if "= # The accounts live in one place" not in raw:
            continue
        crlf = b"\r\n" in raw.encode("utf-8")
        text = raw.replace("\r\n", "\n")
        patched, count = BROKEN.subn(r"\g<indent>", text)
        if not count:
            print("NOT MATCHED:", path.name)
            continue
        data = patched.encode("utf-8")
        if crlf:
            data = data.replace(b"\n", b"\r\n")
        path.write_bytes(data)
        changed.append(path.name)
    print(f"{len(changed)} files corrected")
    return 0


if __name__ == "__main__":
    sys.exit(main())
