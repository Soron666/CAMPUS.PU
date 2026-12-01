"""Record the bundle check's two faults as a rule.

The AGENTS.md is the rule book of this project, and a rule that is
learned the hard way belongs in it.  Both of these were found by running
the check against a real bundle and watching it fail on a bundle that
was perfectly fine.

The file is CRLF and stays CRLF.
"""

from __future__ import annotations

import pathlib

TARGET = pathlib.Path(
    r"C:\Users\Rasel-HR\.minimax-agent\projects\campus-pu\AGENTS.md"
)

MARKER = "134. **The bundle check keeps its own accounts"

OLD = """    installation.


## Things that are known to be awkward
"""

NEW = """    installation.
134. **The bundle check keeps its own accounts, and reads the doctor's
    complaints where they are.** The accounts live in one place on the
    machine, so the check must point `CAMPUS_PU_ACCOUNTS_DIR` at a place
    of its own: otherwise it makes its throwaway account in the
    student's own database, and the second run of the check finds that
    account already there and refuses to make it again. The doctor
    answers two probe questions and prints the answers, and an answer is
    markdown -- it carries its own `- ` bullets -- so the complaints are
    read from under the `PROBLEMS` heading, not from every line that
    begins with a dash.


## Things that are known to be awkward
"""


def main() -> int:
    raw = TARGET.read_bytes().decode("utf-8")
    if MARKER in raw:
        print("already done")
        return 0
    text = raw.replace("\r\n", "\n")
    if OLD not in text:
        raise SystemExit("the file does not contain what was expected")
    text = text.replace(OLD, NEW, 1)
    # The file is CRLF, and it stays CRLF.
    TARGET.write_bytes(text.replace("\n", "\r\n").encode("utf-8"))
    print("rule 134 is in AGENTS.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
