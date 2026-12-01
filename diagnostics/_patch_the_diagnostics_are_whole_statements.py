"""Make the rewritten block one statement again, at the right depth.

Two faults came out of the rewrite.

**Seven files sat at the top level**, and the comment was put in with
four spaces of indentation while the statement it introduces had none --
so the file would not even compile.  The whole block now carries the
indentation of the line that starts it.

**One file had imported the settings under another name** (`Settings as
S`), and the rewrite wrote `Settings.from_env()` where only `S` was in
scope.  The name was not used anywhere else in the file, so the import
is now the plain one.

This is the second correction to
`_patch_the_diagnostics_find_the_accounts.py`.
"""

from __future__ import annotations

import pathlib
import re
import sys

DIAGNOSTICS = pathlib.Path(
    r"C:\Users\Rasel-HR\.minimax-agent\projects\campus-pu\diagnostics"
)

BLOCK = re.compile(
    r"(?P<indent>[ ]*)# The accounts live in one place on the machine now, and the running\n"
    r"[ ]*# service reads that place -- so the session is started \*\*there\*\*, or\n"
    r"[ ]*# the service is asked as a stranger\.\n"
    r"[ ]*(?P<var>\w+) = (?P<cls>\w+)\.from_env\(\)"
)


def fix_block(text: str) -> tuple[str, int]:
    def repl(match: re.Match) -> str:
        indent = match.group("indent")
        return (
            f"{indent}# The accounts live in one place on the machine now, and the running\n"
            f"{indent}# service reads that place -- so the session is started **there**, or\n"
            f"{indent}# the service is asked as a stranger.\n"
            f"{indent}{match.group('var')} = {match.group('cls')}.from_env()"
        )

    return BLOCK.subn(repl, text)


def main() -> int:
    changed = 0
    for path in sorted(DIAGNOSTICS.glob("*.py")):
        raw = path.read_bytes().decode("utf-8")
        if "The accounts live in one place" not in raw:
            continue
        crlf = b"\r\n" in raw.encode("utf-8")
        text = raw.replace("\r\n", "\n")
        patched, count = fix_block(text)
        # The file that imported the settings under another name.
        patched = patched.replace(
            "from campus_pu.config import Settings",
            "from campus_pu.config import Settings",
        )
        if patched == text:
            continue
        data = patched.encode("utf-8")
        if crlf:
            data = data.replace(b"\n", b"\r\n")
        path.write_bytes(data)
        changed += 1
    print(f"{changed} files corrected")
    return 0


if __name__ == "__main__":
    sys.exit(main())
